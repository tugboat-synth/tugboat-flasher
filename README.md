<p align="center"><img src="docs/banner.svg" alt="Tugboat flasher" width="640"></p>

# tugboat-flasher

Back up, restore and install the firmware of an **M-VAVE FM-1** over USB, from a window or from scripts. It uses the USB
download mode in the chip itself, so it also works when the firmware on the FM-1 does not.

> **A fork of [M-Flasher](https://github.com/jvitkauskas/m-flasher) by Julius Vitkauskas**, who wrote nearly all of it, for
> [Tugboat](https://github.com/tugboat-synth/tugboat-fm1). **This version has not run on an FM-1 yet, only on simulated
> ones.** For a tested, signed download use the original. Not affiliated with M-VAVE or JieLi; at your own risk.

![Tugboat Flasher connected to a simulated FM-1 with Tugboat on it: the device, the actions and the flash map](docs/screenshot.png)

## What the fork adds

- **Tugboat's flash map**: modules, wavetables, loops and the rest are shown as what they are.
- **Tugboat's package**: an update keeps your sounds, settings and wavetables; over another firmware it is a clean install.
- **Scripts**: `--json`, `--dry-run`, `compare`, and on macOS a `session` that asks for the password once.
- **A pretend FM-1** to try it all on: `TUGFLASHER_SIM=copy-of-a-backup.bin`.
- **[A test bench](bench/README.md)** for a real FM-1: the bootloader from RAM, the running firmware, checked installs.
- Tugboat's look.

Everything else is M-Flasher's: the backup before every first write, writing only what changes, checking all of it
([safety](docs/safety.md)), and the SMK-37.

## Use

```sh
cargo build --release                       # Rust; then target/release/tugboat-flasher opens the window
tugboat-flasher download-mode               # a running FM-1 into download mode
tugboat-flasher backup
tugboat-flasher firmware tugboat.fwsc --dry-run
```

With the Tugboat bootloader or m-bootloader, holding **REC** while switching on is download mode too. Usually you don't need
this program to update Tugboat: its [web page](https://tugboat-synth.github.io/tugboat-fm1/) does that.

- [Using it](docs/usage.md): each system, the actions, the command line, scripts
- [Safety](docs/safety.md): what is checked before and after every write
- [How it works](docs/development.md): the protocol, the source, building, what was tested

## Credits and license

MIT ([LICENSE](LICENSE)). M-Flasher, its flash loader and
[m-bootloader](https://github.com/jvitkauskas/m-bootloader): Julius Vitkauskas
([support the original](https://ko-fi.com/jvitkauskas)). The protocol follows
[jl-uboot-tool](https://github.com/kagaimiq/jl-uboot-tool) by kagaimiq, and the safety rules those of
[MvaveFM1Unbricker](https://github.com/Quixotic7/MvaveFM1Unbricker) and
[FM-1 Transporter](https://github.com/kurogedelic/FM-1-transporter). Bundled files: [data/NOTICE.md](data/NOTICE.md),
[assets/README.md](assets/README.md).
