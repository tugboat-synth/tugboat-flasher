# SPDX-License-Identifier: MIT
"""A pretend FM-1 in MIDI mode or the RAM stage, to test the flasher itself."""
import struct
import zlib

from . import mboot


class SimPort:
    name = "FM-1 Update (simulated)"

    def __init__(self, flash, kind=2, stock=False, break_read=None, unit_id="00" * 8, capacity=None):
        self.flash, self.kind, self.stock, self.break_read = flash, kind, stock, break_read
        self.uid, self.cap, self.out, self.sent = bytes.fromhex(unit_id), capacity or len(flash), [], []

    def send(self, msg):
        self.sent.append(msg)
        got = mboot.parse(msg)
        if not got:
            return
        cmd, body = got
        if cmd == 0x11:
            return self._put(cmd, b"ota-FM-1_900".ljust(27, b"\0"))
        if cmd == 0x12 and not self.stock:
            return self._put(cmd, b"MBOOT\x01" + struct.pack("<BBHII8s", self.kind, 1, 0x980F, self.cap, 0x856014,
                                                            self.uid) + b"\0\0" + b"3.1-sim\0")
        if cmd in (0x23, 0x24) and len(body) == 8:
            at, n = struct.unpack_from("<I", body, 1)[0], int.from_bytes(body[5:8], "little")
            if n and body[0] == 0 and at + n <= len(self.flash) and (cmd == 0x24 or n <= 512):
                part = bytearray(self.flash[at:at + n])
                if cmd == 0x24:
                    return self._put(cmd, body + struct.pack("<I", zlib.crc32(part)))
                if self.break_read is not None and at <= self.break_read < at + n:
                    part[self.break_read - at] ^= 1
                return self._put(cmd, body + part)
        self._put(0, b"\x01")

    def _put(self, cmd, body):
        self.out.append(mboot.frame(cmd, body))

    def recv(self, _seconds):
        return self.out.pop(0) if self.out else None

    def drain(self):
        self.out.clear()

    def close(self):
        pass
