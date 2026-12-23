#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The flasher's own tests, on a pretend FM-1 and a pretend M-Flasher (no root, no USB)."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import random
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
from tugflash import helper, mboot, session  # noqa: E402
from tugflash.sim import SimPort  # noqa: E402

_l = importlib.machinery.SourceFileLoader("cli", str(Path(__file__).resolve().parent / "tugboat-flasher"))
cli = importlib.util.module_from_spec(importlib.util.spec_from_loader("cli", _l))
_l.exec_module(cli)

FLASH = random.Random(7).randbytes(0x20000)
UNIT = {"unit id": "0102030405060708", "chip key": "0x980F"}


def run(port, image=FLASH, unit=UNIT):
    rep = cli.Report()
    with contextlib.redirect_stdout(io.StringIO()):
        cli.test_reads(rep, mboot.Mboot(port), image, unit, 600)
    return [n for n, ok, _ in rep.rows if not ok]


class Flasher(unittest.TestCase):
    def test_good(self):
        self.assertEqual(run(SimPort(FLASH, unit_id=UNIT["unit id"])), [])

    def test_changed_flash(self):
        other = bytearray(FLASH)
        other[0x5123] ^= 4
        self.assertIn("the whole flash is the backup's", run(SimPort(bytes(other), unit_id=UNIT["unit id"])))

    def test_wrong_read(self):
        bad = run(SimPort(FLASH, unit_id=UNIT["unit id"], break_read=0x8000))
        self.assertEqual(bad, ["600 reads as the backup has them"])

    def test_other_unit(self):
        port = SimPort(FLASH, unit_id="ff" * 8)
        self.assertEqual(run(port), ["the unit the backup is of"])

    def test_stock_firmware_gets_no_read(self):
        port = SimPort(FLASH, stock=True)
        with self.assertRaises(mboot.Refused):
            run(port)
        self.assertEqual({mboot.parse(m)[0] for m in port.sent}, {0x11, 0x12})

    def test_only_reading_commands(self):
        dev = mboot.Mboot(SimPort(FLASH))
        dev.get_info()
        for cmd in set(range(256)) - {0x11, 0x12, 0x23, 0x24}:
            with self.assertRaises(ValueError):
                dev._ask(cmd)
        with self.assertRaises(ValueError):
            mboot.Mboot(SimPort(FLASH)).read(0, 4)

    def test_boot_file(self):
        def boot(payload):
            h = bytes([1, 0]) + len(payload).to_bytes(2, "little") + (0x1C02000).to_bytes(4, "little") + b"\x11\0\0\0"
            h += cli.crc16(payload).to_bytes(2, "little")
            return h + cli.crc16(h).to_bytes(2, "little") + payload

        def bad(new):
            rep = cli.Report()
            with contextlib.redirect_stdout(io.StringIO()):
                cli.check_boot(rep, new, boot(base), 0x200)
            return [n for n, ok, _ in rep.rows if not ok]
        base = FLASH[:0x400]
        self.assertEqual(bad(boot(base[:0x54] + b"x" + base[0x55:])), [])
        self.assertEqual(bad(boot(base[:0x90] + bytes([base[0x90] ^ 1]) + base[0x91:])), ["first stage: the release's code"])
        self.assertIn("checksum of the payload", bad(boot(base)[:-1] + bytes([base[-1] ^ 1])))

    def test_installed_boot(self):
        boot = b"\1\0" + (300).to_bytes(2, "little") + bytes(12) + FLASH[:300]
        rec = bytes(4) + (0xA0).to_bytes(4, "little") + bytes(8) + b"uboot.boot".ljust(16, b"\0")
        image = bytes(0x20) + cli.enc(rec) + bytes(0x60) + cli.enc(boot[:16]) + cli.enc(boot[16:]) + bytes(64)
        self.assertEqual(cli.installed_boot(image), boot)
        self.assertEqual(cli.installed_boot(bytes(0x5000)), b"")

    def session(self, write):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fake = Path(tmp.name, "M-Flasher")
        fake.write_text('#!/bin/sh\necho "args: $*"\nread a; echo "typed: $a"\n'
                        '[ "$1" = backup ] && printf abc > "$2/x.bin"\n[ "$1" = run-ram ] && cat "$2"\nexit 0\n')
        fake.chmod(0o755)
        old, session.SOCKET = session.SOCKET, tmp.name + "/s"
        self.addCleanup(setattr, session, "SOCKET", old)
        t = threading.Thread(target=helper.serve, args=(fake, os.getuid(), session.SOCKET, 5, write, tmp.name))
        t.start()
        while not os.path.exists(session.SOCKET):
            time.sleep(0.01)
        time.sleep(0.05)
        self.addCleanup(t.join)

    def test_session(self):
        self.session(False)
        self.assertEqual(os.stat(session.SOCKET).st_mode & 0o777, 0o600)
        self.assertEqual(session.state(), "read")
        self.assertEqual(session.ask("backup")["files"], {"x.bin": b"abc"})
        self.assertIn("hello", session.ask("run-ram", b"hello")["out"])
        self.assertIn("--read 0x01C7C000:256 ", session.ask("read-ram", b"x", at=0x1C7C000, length=256)["out"])
        self.assertEqual(session.ask("read-ram", b"x", at="0;x", length=1)["rc"], 125)
        self.assertIn("typed: no", session.ask("plan-bootloader", b"x")["out"])
        for verb in ("bootloader", "restore"):
            self.assertEqual(session.ask(verb, b"x")["rc"], 126)
        for verb in ("firmware", "sh", "", None, ["info"]):
            r = session.ask(verb) if not isinstance(verb, list) else {"rc": 125}
            self.assertEqual(r["rc"], 125)
        self.assertEqual(session.ask("info", b"x")["rc"], 125)
        self.assertEqual(session.ask("stop")["out"], "stopped")
        time.sleep(0.1)
        self.assertIsNone(session.state())

    def test_session_write(self):
        self.session(True)
        self.assertIn("--yes", session.ask("bootloader", b"x")["out"])
        self.assertEqual(session.ask("stop")["rc"], 0)


class Tune(unittest.TestCase):
    def test_every_note_ends_and_the_parts_fit(self):
        from tugflash import tune
        self.assertEqual([sum(n for _, n in p) for p in (tune.VERSE, tune.CHORUS)], [32, 32])
        now, sent = [0.0], []
        notes = tune.play(lambda m: sent.append(m), 30, lambda: now[0], lambda s: now.__setitem__(0, now[0] + s))
        held = {}
        for m in sent:
            held[m[1]] = held.get(m[1], 0) + (1 if m[0] == 0x90 else -1)
            self.assertIn(held[m[1]], (0, 1))
        self.assertEqual(set(held.values()), {0})
        self.assertGreater(notes, 200)
        self.assertLess(abs(now[0] - 30), 8)


if __name__ == "__main__":
    unittest.main()
