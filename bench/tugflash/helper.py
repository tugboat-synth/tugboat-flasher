# SPDX-License-Identifier: MIT
"""The part that runs as root, so that macOS asks for the password once a session: it runs M-Flasher, and only the commands
in VERBS. Started by session.py; python's own library only, one file, as it is copied out and run alone.
  helper.py UID SOCKET IDLE_SECONDS WRITE(0|1) M-FLASHER.app
It copies M-Flasher to where only root can change it and runs the copy, if its signature is the author's.
A request and an answer are each one JSON line. Files go through the socket, so no path of the caller's is opened as root."""
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

SIGNER = 'anchor apple generic and identifier "io.github.jvitkauskas.m-flasher" and certificate leaf[subject.OU] = "W9Y559G5ND"'
# name: (M-Flasher's arguments, a file wanted, does it write the flash)
VERBS = {
    "find": (["find"], False, False),
    "info": (["info"], False, False),
    "restart": (["restart"], False, False),
    "backup": (["backup", "{dir}"], False, False),
    "run-ram": (["run-ram", "{file}", "--addr", "0x01C28000"], True, False),
    "read-ram": (["run-ram", "{file}", "--addr", "0x01C28000", "--read", "{range}", "-o", "{dir}/ram.bin"], True, False),
    "plan-bootloader": (["bootloader", "--file", "{file}", "--backup-dir", "{dir}"], True, False),
    "bootloader": (["bootloader", "--file", "{file}", "--backup-dir", "{dir}", "--yes"], True, True),
    "restore": (["restore", "{file}", "--backup-dir", "{dir}", "--yes"], True, True),
}
MAX = 8 << 20


def answer(flasher, req, write, work):
    verb = VERBS.get(req.get("verb"))
    if verb is None:
        return {"rc": 125, "out": "not one of the helper's commands"}
    argv, wants_file, writes = verb
    if writes and not write:
        return {"rc": 126, "out": "this session may not write: start one with --write"}
    if wants_file != ("file" in req):
        return {"rc": 125, "out": "a file is " + ("missing" if wants_file else "not wanted")}
    at, n = req.get("at", 0), req.get("length", 0)
    if not (type(at) is int and type(n) is int and 0 <= at < 1 << 32 and 0 <= n <= 1 << 20):
        return {"rc": 125, "out": "a wrong range"}
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        folder, given = Path(tmp, "out"), Path(tmp, "given.bin")
        folder.mkdir()
        if wants_file:
            given.write_bytes(base64.b64decode(req["file"], validate=True))
            if "side" in req:
                given.with_suffix(".json").write_bytes(base64.b64decode(req["side"], validate=True))
        args = [a.format(file=given, dir=folder, range=f"0x{at:08X}:{n}") for a in argv]
        try:
            # (a write's plan is shown first and needs a typed yes: "no" makes it only the plan)
            r = subprocess.run([str(flasher), *args], input="no\n", capture_output=True, text=True, timeout=180,
                               cwd=tmp, env={"HOME": tmp, "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "TMPDIR": tmp})
            rc, out = r.returncode, r.stdout + r.stderr
        except subprocess.TimeoutExpired as e:
            rc, out = 124, f"no end after {e.timeout:.0f} s"
        files = {p.name: base64.b64encode(p.read_bytes()).decode() for p in sorted(folder.rglob("*")) if p.is_file()}
    return {"rc": rc, "out": out, "files": files}


def serve(flasher, uid, path, idle, write, work):
    s = socket.socket(socket.AF_UNIX)
    if os.path.lexists(path):
        os.unlink(path)
    old = os.umask(0o177)
    s.bind(path)
    os.umask(old)
    os.chown(path, uid, -1)
    s.listen(1)
    s.settimeout(idle)
    try:
        while True:
            try:
                c, _ = s.accept()
            except socket.timeout:
                return
            with c, c.makefile("rwb") as f:
                c.settimeout(200)
                try:
                    req = json.loads(f.readline(MAX))
                    if req.get("verb") == "stop":
                        f.write(b'{"rc": 0, "out": "stopped"}\n')
                        return
                    if req.get("verb") == "status":
                        out = {"rc": 0, "out": "write" if write else "read"}
                    else:
                        out = answer(flasher, req, write, work)
                    f.write(json.dumps(out).encode() + b"\n")
                except (ValueError, TypeError, OSError, AttributeError) as e:
                    print("request:", e, file=sys.stderr)
    finally:
        s.close()
        os.unlink(path)


def main(root="/var/root"):
    if os.geteuid() == 0:
        os.setgid(0)
        os.setuid(0)                                 # (started with the user's real id)
        os.dup2(1, 2)                                # both to the keeper's log
    uid, path, idle, write = int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4] == "1"
    with tempfile.TemporaryDirectory(prefix="tugboat-flasher-", dir=root) as tmp:
        # (in root's own folder: the caller's TMPDIR comes along, and there the caller could swap it)
        # a copy that only root can change, checked after copying; never write inside it, macOS stops a changed app
        copy, work = Path(tmp, "M-Flasher.app"), Path(tmp, "work")
        work.mkdir()
        shutil.copytree(sys.argv[5], copy, symlinks=True)
        subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", "-R=" + SIGNER, str(copy)],
                       check=True)
        serve(copy / "Contents/MacOS/M-Flasher", uid, path, idle, write, work)


if __name__ == "__main__":
    main()
