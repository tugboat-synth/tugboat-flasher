#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The bench's own tests, on a pretend FM-1 (no root, no USB). The installs run the built Tugboat Flasher on its
simulated unit; without a build they are left out."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
from tugbench import flasher, mboot  # noqa: E402
from tugbench.sim import SimPort  # noqa: E402

_l = importlib.machinery.SourceFileLoader("cli", str(Path(__file__).resolve().parent / "tugboat-bench"))
cli = importlib.util.module_from_spec(importlib.util.spec_from_loader("cli", _l))
_l.exec_module(cli)

FLASH = random.Random(7).randbytes(0x20000)
UNIT = {"unit id": "0102030405060708", "chip key": "0x980F"}


def run(port, image=FLASH, unit=UNIT):
    rep = cli.Report()
    with contextlib.redirect_stdout(io.StringIO()):
        cli.test_reads(rep, mboot.Mboot(port), image, unit, 600)
    return [n for n, ok, _ in rep.rows if not ok]


class Bench(unittest.TestCase):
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


BUILT = Path(__file__).resolve().parent.parent / "target/release/tugboat-flasher"


@unittest.skipUnless(BUILT.is_file(), "no built Tugboat Flasher")
class Installs(unittest.TestCase):
    """A blank flash: enough for the whole way through the program and back."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.unit = self.tmp / "unit.bin"
        self.unit.write_bytes(b"\xff" * 0x100000)
        env = mock.patch.dict(os.environ, TUGFLASHER_SIM=str(self.unit), TUGBOAT_FLASHER=str(BUILT))
        env.start()
        self.addCleanup(env.stop)

    def backup(self):
        image, side = flasher.full_backup()
        out = self.tmp / "backup.bin"
        cli.save(out, image, json.loads(side))
        return out

    def test_find_and_backup(self):
        self.assertTrue(flasher.download_mode())
        image, side = flasher.full_backup()
        self.assertEqual(image, self.unit.read_bytes())
        self.assertEqual(json.loads(side)["chip key"].lower(), "0x980f")

    def install(self, change, write):
        old = self.backup()
        new = bytearray(old.read_bytes())
        change(new)
        cli.save(self.tmp / "new.bin", bytes(new), json.loads(old.with_suffix(".json").read_text()))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch("tugbench.midi.Midi") as midi:
            midi.return_value.wait.return_value = mock.Mock()
            midi.return_value.wait.return_value.name = "FM-1"
            rc = cli.cmd_install_image(mock.Mock(image=self.tmp / "new.bin", backup=old, write=write))
        return rc, bytes(new), out.getvalue()

    def test_install_image(self):
        def change(f):
            f[0x5000:0x7000] = FLASH[:0x2000]
        rc, new, said = self.install(change, False)
        self.assertEqual((rc, self.unit.read_bytes()), (0, b"\xff" * 0x100000), said)
        (self.tmp / "new.bin").unlink(), (self.tmp / "backup.bin").unlink()
        rc, new, said = self.install(change, True)
        self.assertEqual(self.unit.read_bytes(), new, said)
        self.assertEqual(rc, 0, said)

    def test_the_boot_area_and_the_key_stay(self):
        for at in (0x100, 0xFF010):
            def change(f, at=at):
                f[at] = 0
            rc, _, said = self.install(change, True)
            self.assertEqual((rc, self.unit.read_bytes()), (1, b"\xff" * 0x100000), said)
            (self.tmp / "new.bin").unlink(), (self.tmp / "backup.bin").unlink()


class Tune(unittest.TestCase):
    def test_every_note_ends_and_the_parts_fit(self):
        from tugbench import tune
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
