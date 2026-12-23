#!/bin/sh
# ram/reader.bin, with a pi32v2 LLVM (TOOLCHAIN)
set -e
cd "$(dirname "$0")"
T=${TOOLCHAIN:-$HOME/.pi32v2-mboot/llvm}/bin
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
printf 'ENTRY(entry)\nSECTIONS { . = 0x01C28000; .text : { *(.entry) *(.text*) *(.rodata*) *(.data*) *(.bss*) } /DISCARD/ : { *(.comment) *(.note*) } }\n' > "$W/l.ld"
"$T/clang" --target=pi32v2 -mcpu=r3 -Os -ffreestanding -fno-builtin -Wall -Wextra -c reader.c -o "$W/r.o"
"$T/ld.lld" -T "$W/l.ld" -o "$W/r.elf" "$W/r.o"
"$T/llvm-objcopy" -O binary "$W/r.elf" reader.bin
[ -n "$SHOW" ] && "$T/llvm-objdump" -d "$W/r.elf"
wc -c reader.bin
