# The test bench

Automatic tests and checked installs for a real M-VAVE FM-1, on top of Tugboat Flasher's command line and
[m-bootloader](https://github.com/jvitkauskas/m-bootloader)'s MIDI protocol. macOS only for now (its MIDI part); Python 3,
nothing to install.

```sh
cargo build --release                      # in the folder above; or TUGBOAT_FLASHER=/path/to/tugboat-flasher
../target/release/tugboat-flasher session start      # one password (add --write for installs)
./tugboat-bench test-ram --stage stage-ram.bin --backup fm1.bin
../target/release/tugboat-flasher session stop
```

| Command | What it does | Writes flash |
| --- | --- | --- |
| `check-boot` | a bootloader file against a release that ran on hardware: checksums, size, the same first stage | no |
| `read-ram` | the chip's memory after download mode, e.g. a crash record (`ram/reader.c`) | no |
| `test-ram` | runs the bootloader's code from RAM; the whole flash and 2,048 reads against a backup | no |
| `test-firmware` | the running Tugboat: every value, then a tune (`--stress`: random chords, a lot of them), still answering | no |
| `compose` | the flash as a clean install leaves it, in a file: to test in simulation first | no |
| `install-image` | such a file or a backup: the backup checked, every byte compared after, started | with `--write` |
| `install-boot` | all checks and the plan; only with `--write` the install, then the flash read back and compared | with `--write` |

The FM-1 has to be in download mode, except for `test-firmware`: hold REC while switching it on (with m-bootloader).
Its screen stays dark or as it was then. Switch it off and on to leave.

`test-ram` runs code you give it on the FM-1, and such code could write its flash: use files you built or trust.

`ble/` measures Bluetooth MIDI against USB; `ram/` is the program that reads the chip's memory.

These checks ran on an FM-1 on 2026-12-22, then on top of the signed M-Flasher 0.13.0 (the first commit of this folder).
On this program they have run on simulated units only.

## Tests

`python3 test_bench.py`: on a pretend FM-1; the installs on the built Tugboat Flasher and its simulated unit.
