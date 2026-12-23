# SPDX-License-Identifier: MIT
"""An M-UPGRADE package (.fwsc) opened, every checksum on the way (docs/SPEC.md §5.6 of the bootloader)."""
import struct

BLOCK, KEEP, SENTINEL, MIN_PREFIX = 0x30, 0x2F, 0x7D, 20


def enc(data):
    """The packages' and the boot area's coding; its own inverse."""
    key, out = 0xFFFF, bytearray()
    for b in data:
        out.append(b ^ key & 0xFF)
        key = (key << 1 ^ (0x1021 if key & 0x8000 else 0)) & 0xFFFF
    return bytes(out)


def crc16(data):
    c = 0
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = (c << 1 ^ 0x1021 if c & 0x8000 else c << 1) & 0xFFFF
    return c


def flash_bin(raw):
    """(identity, the flash image the package installs, its boot area a stand-in)."""
    prefix = 0
    while prefix < MIN_PREFIX or raw[prefix * BLOCK + KEEP] == SENTINEL:
        prefix += 1
        if (prefix + 1) * BLOCK > len(raw):
            raise ValueError("not a package")
    name = bytearray()
    for i in range(prefix):
        m = raw[i * BLOCK + KEEP]
        if m == SENTINEL:
            break
        name.append(m - i - 1 & 255)
    image = b"".join(raw[i * BLOCK:i * BLOCK + KEEP] for i in range(prefix)) + raw[prefix * BLOCK:]
    head = enc(image[:64])
    list_crc, total, count = struct.unpack_from("<HIH", head, 2)
    table = image[64:64 + 80 * count]
    if crc16(head[2:]) != struct.unpack_from("<H", head)[0] or total != len(image) or crc16(table) != list_crc:
        raise ValueError("the package's list is damaged")
    for i in range(count):
        kind, _, crc, at, size = struct.unpack_from("<HHHxxII", enc(table[80 * i:80 * i + 80]))
        if kind == 0:
            data = image[at:at + size]
            if len(data) != size or crc16(data) != crc:
                raise ValueError("the package's flash image is damaged")
            return name.decode("ascii"), data
    raise ValueError("no flash image in the package")
