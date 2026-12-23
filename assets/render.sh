#!/bin/sh
# The PNGs and the .ico from their SVGs (rsvg-convert, Python 3): the window's masthead and icon, macOS's app icon,
# Linux's and Windows' icons. The SVGs come from tugboat-fm1's tools/gen_family.py.
set -e
cd "$(dirname "$0")"
rsvg-convert -h 320 masthead.svg -o masthead.png
rsvg-convert -w 1024 ../macos/icon.svg -o ../macos/icon.png
rsvg-convert -w 256 ../macos/icon.svg -o icon-256.png
rsvg-convert -w 256 icon.svg -o ../linux/tugboat-flasher.png
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
for s in 16 24 32 48 64 128 256; do rsvg-convert -w $s icon.svg -o "$tmp/$s.png"; done
python3 - "$tmp" ../windows/tugboat-flasher.ico <<'PY'
import struct, sys
from pathlib import Path
pngs = [(s, Path(sys.argv[1], f"{s}.png").read_bytes()) for s in (16, 24, 32, 48, 64, 128, 256)]
at, head, body = 6 + 16 * len(pngs), struct.pack("<3H", 0, 1, len(pngs)), b""
for s, d in pngs:
    head += struct.pack("<4B2H2I", s % 256, s % 256, 0, 0, 1, 32, len(d), at + len(body))
    body += d
Path(sys.argv[2]).write_bytes(head + body)
PY
