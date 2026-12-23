# SPDX-License-Identifier: MIT
"""How much later the FM-1's own notes arrive over Bluetooth than over USB: its arpeggiator plays, both ports are timed.
Usage: python3 ble/outgoing.py USB-PORT BLUETOOTH-PORT SECONDS. The settings it changes are put back."""
import ctypes as C
import importlib.machinery
import importlib.util
import statistics as st
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tugflash.midi import Midi, Port                                                   # noqa: E402

loader = importlib.machinery.SourceFileLoader("flasher", str(ROOT / "tugboat-flasher"))
fl = importlib.util.module_from_spec(importlib.util.spec_from_loader("flasher", loader))
loader.exec_module(fl)


class Timebase(C.Structure):
    _fields_ = [("numer", C.c_uint32), ("denom", C.c_uint32)]


tb = Timebase()
C.CDLL(None).mach_timebase_info(C.byref(tb))


class Timed(Port):
    """the note-ons too, with the time macOS gave their packet"""
    def __init__(self, *a):
        self.notes = []
        super().__init__(*a)

    def _read(self, lst, ref, src):
        n, at = C.c_uint32.from_address(lst).value, lst + 4
        for _ in range(n):
            when, size = C.c_uint64.from_address(at).value, C.c_uint16.from_address(at + 8).value
            b = C.string_at(at + 10, size)
            i = 0
            while i + 2 < len(b) and b[0] != 0xF0 and self.part is None:
                if b[i] & 0xF0 == 0x90 and b[i + 2]:
                    self.notes.append((when * tb.numer / tb.denom / 1e6, b[i + 1]))
                i += 3
            at = (at + 10 + size + 3) & ~3
        super()._read(lst, ref, src)


def val(b):
    return (b[0] | b[1] << 7) - 8192


def main():
    midi = Midi()
    midi.open = lambda port: Timed(midi, *port)
    usb = midi.wait(lambda n: n.startswith(sys.argv[1]), 5)
    ble = midi.wait(lambda n: n.startswith(sys.argv[2]), 20)
    if not usb or not ble:
        raise SystemExit("both ports are needed")
    info = fl.ed_ask(usb, 1)
    params, globs = info[info.index(0) + 2:info.index(0) + 4]
    names = {(s, i): bytes(fl.ed_ask(usb, 5, s, i)[2:]) for s, n in ((0, params), (1, globs)) for i in range(n)}
    arp = next(i for i in range(params - 2) if all(w in names[0, i + k] for k, w in enumerate((b"MODE", b"RATE", b"OCT"))))
    out = next(i for i in range(globs) if b"KEYS" in names[1, i] and b"SEQ" in names[1, i])
    dump, was = fl.ed_ask(usb, 4), {}
    for s, i, v in ((0, arp, 1), (0, arp + 2, 2), (1, out, 1)):
        k = 2 + 2 * (i if s == 0 else params + i)
        was[s, i] = val(dump[k:k + 2])
        fl.ed_ask(usb, 2 + 1, s, i, (v + 8192) & 127, (v + 8192) >> 7)
    chord = (57, 60, 64, 69)
    try:
        for n in chord:
            usb.send(bytes([0x90, n, 80]))
        time.sleep(float(sys.argv[3]))
    finally:
        for n in chord:
            usb.send(bytes([0x80, n, 0]))
        time.sleep(0.3)
        for (s, i), v in was.items():
            fl.ed_ask(usb, 3, s, i, (v + 8192) & 127, (v + 8192) >> 7)
    print("settings back:", fl.ed_ask(usb, 4) == dump)
    late, j = [], 0
    for t, n in usb.notes:
        while j < len(ble.notes) and ble.notes[j][0] < t - 1:
            j += 1
        hit = next((u for u, m in ble.notes[j:j + 12] if m == n and u - t < 90), None)
        if hit is not None:
            late.append(hit - t)
    late.sort()
    if not late:
        raise SystemExit(f"no notes to compare: USB {len(usb.notes)}, Bluetooth {len(ble.notes)}")

    def q(f):
        return late[int(f * (len(late) - 1))]
    print(f"notes: USB {len(usb.notes)}, Bluetooth {len(ble.notes)}, matched {len(late)}")
    print(f"Bluetooth after USB: min {late[0]:.1f} median {q(.5):.1f} mean {st.mean(late):.1f} p90 {q(.9):.1f} "
          f"p99 {q(.99):.1f} max {late[-1]:.1f} sd {st.pstdev(late):.1f} ms")


if __name__ == "__main__":
    main()
