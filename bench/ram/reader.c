/* SPDX-License-Identifier: MIT
 * Reads the FM-1's memory over the chip's download mode: M-Flasher's run-ram --read (FD61). Nothing else: no flash, no
 * write. The contract: m-bootloader's docs/SPEC.md §10.1. Build: ram/build.sh */
#include <stdint.h>

typedef int (*xfer_fn)(const void *buf, uint32_t len);
typedef int (*handler_fn)(const uint8_t *cb, uint8_t *answer);
struct rom { xfer_fn send, receive; volatile handler_fn *slot; };

static xfer_fn send __attribute__((section(".data"))) = (xfer_fn)1;

static int handler(const uint8_t *cb, uint8_t *answer)
{
    const uint8_t *c = cb + 15;
    uint32_t at, n, want, k;
    (void)answer;
    if (c[0] != 0xFD || c[1] != 0x61)
        return 0;                               /* the ROM's own */
    at = (uint32_t)c[2] << 24 | (uint32_t)c[3] << 16 | (uint32_t)c[4] << 8 | c[5];
    n = (uint32_t)c[6] << 8 | c[7];
    want = (uint32_t)cb[8] | (uint32_t)cb[9] << 8 | (uint32_t)cb[10] << 16 | (uint32_t)cb[11] << 24;
    if (n > want)
        n = want;
    for (; n; n -= k, at += k) {
        k = n > 512u ? 512u : n;
        send((const void *)at, k);
    }
    return 1;
}

__attribute__((section(".entry"))) int entry(const struct rom *rom)
{
    send = rom->send;
    *rom->slot = handler;
    return 0;
}
