# SPDX-License-Identifier: MIT
"""Runs Tugboat Flasher's command line. On macOS `session start` first, or it asks for the password every time."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = "Applications/Tugboat Flasher.app/Contents/MacOS/tugboat-flasher"


def program():
    given = os.environ.get("TUGBOAT_FLASHER")
    if given:
        return given
    for p in (HERE.parent.parent / "target/release/tugboat-flasher", Path("/", APP), Path.home() / APP):
        if p.is_file():
            return str(p)
    found = shutil.which("tugboat-flasher")
    if not found:
        raise SystemExit("no Tugboat Flasher: build it (cargo build --release) or name it in TUGBOAT_FLASHER")
    return found


def run(*args, seconds=300, show=True):
    """(exit code, what it said). Nothing is typed for it: a question is answered with no."""
    try:
        r = subprocess.run([program(), *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=seconds)
        rc, out = r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        rc, out = 124, f"no end after {seconds} s"
    if show or rc:
        lines = (x for x in re.split(r"[\r\n]+", out.strip()) if not re.fullmatch(r"\s*\d+%\s*", x))
        print("    | " + "\n    | ".join(lines), flush=True)
    return rc, out


def answer(*args):
    """What it answers with --json."""
    r = subprocess.run([program(), *map(str, args), "--json"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise SystemExit(r.stderr.strip())
    return json.loads(r.stdout)


def download_mode():
    """Is a unit in download mode on USB?"""
    return bool(answer("find")["download_mode"])


def may_write():
    """Whether an install can go ahead without a password in its middle."""
    if sys.platform != "darwin" or os.environ.get("TUGFLASHER_SIM"):
        return True
    return "may write" in run("session", "status", show=False)[1]


def full_backup():
    """(image, its .json) as the unit is now."""
    with tempfile.TemporaryDirectory() as tmp:
        rc, _ = run("backup", tmp, show=False)
        image, side = list(Path(tmp).rglob("*.bin")), list(Path(tmp).rglob("*.json"))
        if rc or len(image) != 1 or len(side) != 1:
            raise SystemExit("no backup")
        return image[0].read_bytes(), side[0].read_bytes()
