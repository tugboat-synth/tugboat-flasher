# SPDX-License-Identifier: MIT
"""The bootloader's MIDI mode and RAM stage, reading only (docs/SPEC.md §11.6).
Stock firmware erases flash on 0x21 of the same protocol, one bit from the read 0x23, and its checksum does not cover the
command. So only the four commands below can be built, and no read is sent before 0x12 has said that m-bootloader answers."""
import struct
from collections import namedtuple

IDENTITY, INFO, READ, CRC = 0x11, 0x12, 0x23, 0x24
RESTART = bytes.fromhex("F0222435 7EF7")
DOWNLOAD = bytes.fromhex("F0222435 7DF7")
Info = namedtuple("Info", "kind flags chip_key capacity jedec unit_id version")


def pack7(data):
    acc = bits = 0
    out = bytearray()
    for b in data:
        acc |= b << bits
        bits += 8
        while bits >= 7:
            out.append(acc & 0x7F)
            acc >>= 7
            bits -= 7
    if bits:
        out.append(acc & 0x7F)
    return bytes(out)


def unpack7(data):
    acc = bits = 0
    out = bytearray()
    for b in data:
        acc |= (b & 0x7F) << bits
        bits += 7
        while bits >= 8:
            out.append(acc & 0xFF)
            acc >>= 8
            bits -= 8
    return bytes(out)


def frame(cmd, body=b""):
    raw = b"\x00\x59" + bytes([cmd]) + len(body).to_bytes(3, "little") + body + bytes([~sum(body) & 0xFF])
    return b"\xF0" + pack7(raw) + b"\xF7"


def parse(msg):
    """(command, body), or None for anything else."""
    raw = unpack7(msg[1:-1])
    if len(raw) < 7 or raw[:2] != b"\x00\x59":
        return None
    n = int.from_bytes(raw[3:6], "little")
    if len(raw) < 7 + n or raw[6 + n] != ~sum(raw[6:6 + n]) & 0xFF:
        return None
    return raw[2], raw[6:6 + n]


class Refused(Exception):
    pass


class Mboot:
    def __init__(self, port):
        self.port, self.info = port, None

    def _ask(self, cmd, body=b"", seconds=3.0):
        if cmd not in (IDENTITY, INFO, READ, CRC):
            raise ValueError("not a reading command")
        if cmd in (READ, CRC) and self.info is None:
            raise ValueError("ask for info first")
        self.port.drain()
        self.port.send(frame(cmd, body))
        while True:
            msg = self.port.recv(seconds)
            if msg is None:
                raise TimeoutError(f"no answer to 0x{cmd:02x}")
            got = parse(msg)
            if got and got[0] == cmd:
                return got[1]
            if got and got[0] == 0:
                raise Refused(got[1].hex())

    def identity(self):
        return self._ask(IDENTITY).rstrip(b"\0").decode("ascii")

    def get_info(self):
        b = self._ask(INFO)
        if b[:6] != b"MBOOT\x01":
            raise ValueError("not m-bootloader's protocol 1")
        kind, flags, key, cap, jedec, uid = struct.unpack_from("<BBHII8s", b, 6)
        self.info = Info(kind, flags, key, cap, jedec, uid.hex(), b[28:].split(b"\0")[0].decode("ascii"))
        return self.info

    @staticmethod
    def _range(addr, count):
        return b"\0" + struct.pack("<I", addr) + count.to_bytes(3, "little")

    def read(self, addr, count):
        head = self._range(addr, count)
        b = self._ask(READ, head)
        if b[:8] != head or len(b) != 8 + count:
            raise ValueError("an answer to another read")
        return b[8:]

    def crc(self, addr, count):
        head = self._range(addr, count)
        b = self._ask(CRC, head, 10.0)
        if b[:8] != head or len(b) != 12:
            raise ValueError("an answer to another range")
        return struct.unpack("<I", b[8:])[0]
