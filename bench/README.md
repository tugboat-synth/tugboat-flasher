# Tugboat Flasher

Automatic tests, backups and installs for a real M-VAVE FM-1, from the command line. It uses
[m-bootloader](https://github.com/jvitkauskas/m-bootloader)'s MIDI protocol and
[M-Flasher](https://github.com/jvitkauskas/m-flasher), both by Julius Vitkauskas. macOS only for now; Python 3, nothing to
install. Not affiliated with M-VAVE.

```sh
./tugboat-flasher session start      # one password, then USB access until it is unused for 30 minutes
./tugboat-flasher find
./tugboat-flasher backup ~/Documents
./tugboat-flasher test-ram --stage stage-ram.bin --backup fm1.bin
./tugboat-flasher session stop
```

| Command | What it does | Writes flash |
| --- | --- | --- |
| `check-boot` | a bootloader file against a release that ran on hardware: checksums, size, the same first stage | no |
| `read-ram` | the chip's memory after download mode, e.g. a crash record (`ram/reader.c`) | no |
| `test-ram` | runs the bootloader's code from RAM; the whole flash and 2,048 reads against a backup | no |
| `test-firmware` | the running Tugboat: every value, then a tune (`--stress`: random chords, a lot of them), still answering | no |
| `compose` | the flash as a clean install leaves it, in a file: to test in simulation first | no |
| `install-image` | such a file or a backup: the backup checked, every byte compared after, started | with `--write` |
| `install-boot` | all checks and M-Flasher's plan; only with `--write` the install, then the flash read back and compared | with `--write` |

The FM-1 has to be in download mode, except for `test-firmware`: hold REC while switching it on (with m-bootloader).
Its screen stays dark or as it was then. Switch it off and on to leave.

## The session

macOS gives a USB disk (what the FM-1 is in download mode) to root only. `session start` asks for the password and starts
`tugflash/helper.py` as root. It

- runs M-Flasher only, with a fixed list of commands, from a copy that only root can change, after checking that it is
  signed by its author;
- refuses the writing commands unless started with `session start --write`;
- answers your user only, opens no path you give it (files go through its socket), and ends when unused.

`test-ram` runs code you give it on the FM-1, and such code could write its flash: use files you built or trust.

It wants M-Flasher 0.13.0 or newer, the first signed one, at `~/Library/Application Support/tugboat-flasher/M-Flasher.app`.

## Tests

`python3 test_flasher.py`: on a pretend FM-1 and a pretend M-Flasher.
