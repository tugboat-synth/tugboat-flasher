# SPDX-License-Identifier: MIT
"""The caller's side of helper.py: start it with one password, ask it, stop it."""
import base64
import json
import os
import socket
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = Path.home() / "Library/Application Support/tugboat-flasher/M-Flasher.app"
SOCKET = f"/var/run/tugboat-flasher-{os.getuid()}.sock"
LOG = Path.home() / "Library/Logs/tugboat-flasher.log"


class NoSession(SystemExit):
    pass


def ask(verb, file=None, side=None, seconds=200, **more):
    req = {"verb": verb, **more}
    if file is not None:
        req["file"] = base64.b64encode(file).decode()
    if side is not None:
        req["side"] = base64.b64encode(side).decode()
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(seconds)
        try:
            s.connect(SOCKET)
        except OSError:
            raise NoSession("no session: tugboat-flasher session start (asks for your password once)") from None
        with s.makefile("rwb") as f:
            f.write(json.dumps(req).encode() + b"\n")
            f.flush()
            line = f.readline()
    if not line:
        raise SystemExit(f"the helper gave no answer (see {LOG})")
    r = json.loads(line)
    r["files"] = {n: base64.b64decode(b) for n, b in r.get("files", {}).items()}
    return r


def state():
    """None, "read" or "write"."""
    try:
        return ask("status", seconds=2)["out"]
    except NoSession:
        return None


def start(write, idle):
    now = state()
    if now:
        raise SystemExit(f"a session runs already ({now}); stop it first")
    if not APP.exists():
        raise SystemExit(f"M-Flasher 0.13.0 or newer (the signed one) is wanted at {APP}")
    text = "Tugboat Flasher wants USB access to the FM-1 for this session" + (", and may write its flash." if write else " (no writing).")
    cmd = ["/usr/bin/python3", "-I", str(HERE / "keeper.py"), text,
           "/usr/bin/python3", "-I", str(HERE / "helper.py"), str(os.getuid()), SOCKET, str(idle), "1" if write else "0", str(APP)]
    with open(LOG, "w") as log:
        # (its own session, so that it outlives this command)
        keeper = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True, cwd="/",
                                  env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"})
    while keeper.poll() is None:
        if state():
            return
        time.sleep(0.3)
    raise SystemExit(f"the helper did not start: {LOG.read_text().strip()}")
