# Using Tugboat Flasher

## Installing

There are no downloads yet: build it ([how](development.md#building)). For a signed, ready-made program use the original,
[M-Flasher](https://github.com/jvitkauskas/m-flasher).

**macOS**: `macos/package.sh target/release/tugboat-flasher VERSION` makes `Tugboat Flasher.app`; the command line runs
without it. When it finds the unit:

- it asks for your password in the system's dialog: only an administrator may
  take a USB device from macOS's disk driver. For many commands,
  [one session](#macos-one-password-for-many-commands) asks once;
- macOS asks once whether Tugboat Flasher may access files on a removable volume
  (that is the unit): choose **Allow**.

Start it soon after connecting the unit: left with macOS's disk driver,
the unit may leave download mode after about half a minute.

**Linux**: install the udev rule once, connect the unit, and run `./tugboat-flasher`: see
[linux/README.txt](../linux/README.txt).

**Windows** (10 or 11): run `tugboat-flasher.exe`; Windows asks for administrator rights when it finds the unit.

## Download mode

The unit's chip has a USB download mode built into its ROM, which works even
when the firmware does not. To enter it:

- with the unit running normally and connected: Tugboat Flasher finds it on USB
  MIDI and offers **DOWNLOAD MODE**, which restarts it into download mode
  with a MIDI message (`tugboat-flasher download-mode` on the command line). This
  works with M-VAVE's own firmware (FM-1 015, SMK-37 Pro and Elite 016) and
  Felucca, whichever bootloader the unit has. Firmwares built on them often
  know the message too, but name their MIDI port differently, so Tugboat Flasher
  doesn't recognise them: under HOW TO CONNECT, **CHOOSE ITS MIDI PORT**
  lists the other MIDI ports, and the one you choose is sent the message
  (`tugboat-flasher download-mode --port NAME`; `tugboat-flasher find` lists the ports).
  Only the unit showing up in download mode confirms it; until Tugboat Flasher
  closes, that port then counts as a unit;
- with m-bootloader: hold **REC** (SMK-37: **SEQ REC**) while switching the
  unit on;
- with Felucca, SLOOP or Snoop37 running: hold **OCT-** and **OCT+** for 5 s;
- a unit whose firmware is damaged often ends up there by itself.

Connect it directly with a USB **data** cable, not through a hub. In download
mode the unit's screen stays as it was, and nothing appears in Explorer or
Finder: the system sees an empty disk ("WL82 UBOOT1.00"). Tugboat Flasher finds it
by itself, reads the whole flash and shows the model, the firmware and the
bootloader; the unit's own screen then shows what is going on.

The firmware label comes from names and versions in the installed application.
Some forks keep the original project's screen messages, so the name can still
refer to that project. When the name is unclear, Tugboat Flasher shows the full
product code (for example `FM-1_7654321`) or `unknown` if it can't find one.
`(stock)` means the product code and settings location match a known factory
release. A modified build can keep both. The label does not determine which
hardware Tugboat Flasher detects or which flash areas it can write.

A unit with the stock bootloader and a working stock firmware cannot be put
in download mode from its keys: use **DOWNLOAD MODE**. If the firmware does
not start, the USB_KEY dongle (a Raspberry Pi Pico) still reaches download
mode.

When you are done, unplug the unit and switch it off and on again, or run
`tugboat-flasher restart`: it resets the unit from download mode, without touching
the flash, and waits for the firmware to show up on USB MIDI (the SMK-37's
stock firmware takes about half a minute).

## The actions

| Action | What it writes |
| --- | --- |
| **Back up the whole flash** | nothing: saves the 1 MiB flash image and a `.json` describing it |
| **Restore a backup** | the parts that differ; a backup of another unit keeps this unit's own factory data (calibration, Bluetooth address). With **Keep this unit's bootloader**, not the boot area (16 KiB): an older backup then leaves a newer m-bootloader in place |
| **Install firmware (.fwsc)** | the firmware from an M-VAVE package (or a custom one in the same format); the unit's boot area is kept. Nothing outside the package is erased |
| **Install firmware**, Tugboat's package | on a unit with the same Tugboat layout only the program: sounds, settings and wavetables stay. Over another firmware a clean install: everything saved is erased but the unit's calibration, with a warning |
| **Install m-bootloader** | the boot area only (16 KiB), the build for the identified model; of the unit's boot configuration, which it does not read, only the chip key that firmware installers need is kept |
| **Put back the stock bootloader** | the boot area only, all of it from an official package, the full configuration included |

On a unit with M-VAVE's stock bootloader, the window recommends installing
m-bootloader once it has read the flash, once per unit: with it, a unit whose
firmware doesn't start can be reflashed from its keys, with no extra hardware to
force download mode. **Yes** shows the
change for review, as any write; **No** leaves the unit as it is, and
**Flash bootloader** installs it later.

Use the official `.fwsc` files from M-VAVE's website as they are: no
conversion is needed. FM-1 **016** is supported, including its DX7 data file
and new settings and sequencer layout. An install writes the package's flash
image and what the package says goes elsewhere in flash, nothing else:
outside of that, settings, Bluetooth pairings, presets and sequences stay as
they are, as with M-VAVE's updater and the custom firmwares' own installers.

Some custom firmwares' packages also carry a resource, data the firmware reads
in place (Shrub's wavetables, LOOM-8's and Polly's sounds and styles). One that
names its flash address is written there, as the firmware's own installer does,
when it is whole sectors inside one of the data regions the package's firmware
declares that start at or after the end of its flash image, and doesn't overlap
a resource of the package written before it (one that does is skipped, with a
warning). The plan lists it, and warns when it replaces data on the unit (stock
firmware's synth sounds, for Shrub): that comes back only from a backup. Factory
data (the key and MAC, the SMK-37's calibration) is never written. A resource
that doesn't name its address (Melodee's) is left to the firmware's own
installer, and the plan says so.

Custom firmwares keep data in places of their own, some of it inside what stock
firmware declares as its settings area, so there is no erasing that would be
right for all of them. When switching between 015 and 016, or between firmwares
whose data layouts differ, the app warns. Restore a backup to return to the
earlier firmware with its data.

The **Fame MiniFM** is treated as an FM-1. Either model's package installs on
the other because `MiniFM_016` and `FM-1_016` share a chip key, data layout and
boot area. Tugboat Flasher warns if the installed firmware's model codes conflict
with each other or with the package target. The unit may report a different
model after installation, especially with custom firmware. Check the reported
model after restart before choosing a package in M-UPGRADE. The backup made
before the write brings the original firmware back.

**Old and new flash chips:** FM-1s sold from late 2026, and some SMK-37 Elites
from then, have another flash chip, shown under **Device info** as `0xB36014 (new)`; earlier
ones show `0x856014 (old)` (FM-1) or `0xEB6014 (old)` (SMK-37). Firmware written
before the new chip came may not work fully on it: some keep settings only until
the unit is switched off. Before installing a custom firmware on a unit with the
new chip, check that it supports it.

**`BAD CONFIG` on the unit's screen:** m-bootloader before 1.3 rejects the boot
configuration of FM-1 016, which M-UPGRADE writes when it installs 016, and stops
at its menu on every start. **Boot app** in the menu still starts the firmware.
Installing the bundled m-bootloader fixes it. Over the bundled version, 1.2 and 1.3
start normally, including 1.2 from Melodee's or fm1-base's installer option. m-bootloader
2.0 kept less of the configuration, so 1.3 and older stop with `BAD CONFIG` over 2.0.

**`FAILED -5` on the unit's screen:** Melodee's **Return to official V15**, and
M-UPGRADE on an SMK-37 running Felucca-family firmware, stop there because the
unit's boot area differs from the package's, as it does with any m-bootloader.
The boot area and firmware stay as they were. Restore a backup with Tugboat Flasher
instead, or install the firmware and then put back the stock bootloader.

## Saving a backup

Select **Back up the whole flash**, then **Save full backup…** to choose a
folder and filename. Suggested names, automatic backups and CLI exports
include the model, date, time and installed firmware when known, for example
`fm1-20261220-143052-SHRUB-V2.55.bin`. You can edit the suggested name.
Keep the `.bin` and its matching `.json` together so Tugboat Flasher can check the
image and identify the unit when restoring. Choose a new name if either file
already exists.

Before the first write of each session, Tugboat Flasher automatically saves a
separate recovery backup in the default folder, even if you have already used
**Save full backup…**. If a write fails after erasing starts, a manual backup
can contain a mix of old and new data. While any written sector remains
unverified in that session, the suggested filename ends in `-partial.bin`
and the `.json` records the firmware as `partial`, even if you rename the
export. Writing a different area, such as the bootloader, leaves that warning
in place. Retry the interrupted write or restore the original recovery backup
before switching off the unit.

Before each later write, Tugboat Flasher checks both recovery files. If either is
unavailable or has changed, it saves another copy of the original pair.
If it can't save the copy, the write stops before erasing any sectors.

The **Backups** link opens the default folder, `Documents/Tugboat Flasher/backups`
in your home folder, or `Documents/M-Flasher/backups` if only that one is there.

## The flash map

The unit's 1 MiB flash is drawn as its 256 sectors of 4 KiB, coloured by what
they hold: bootloader, firmware, settings, Bluetooth pairings, factory
calibration, presets, sequences, sounds. When an action is chosen, the sectors
it would change are outlined; while writing, they light up as they are written
and verified. Hover over a sector to see its address and contents.

## Command line

The same executable is a command-line tool when given arguments:

```sh
tugboat-flasher find                 # the units in download mode (and those running, on USB MIDI)
tugboat-flasher download-mode        # switch a running unit to download mode over USB MIDI
tugboat-flasher download-mode --port NAME   # the same, for a port whose name isn't recognised
tugboat-flasher restart              # leave download mode: the unit resets and starts its firmware
tugboat-flasher info                 # what is on the unit
tugboat-flasher backup [DIR]
tugboat-flasher restore BACKUP.bin
tugboat-flasher firmware PACKAGE.fwsc
tugboat-flasher bootloader [--stock PACKAGE.fwsc | --file UBOOT.boot]
tugboat-flasher compare BACKUP.bin   # is the flash still this? writes nothing
tugboat-flasher session start        # macOS: one password for many commands
tugboat-flasher run-ram IMAGE --addr 0x01C28000 [--call FC60]... [--read ADDR:LEN -o OUT]
```

Options: `--device PATH` (with more than one unit), `--board fm1|smk37` (when
the model is uncertain), `--backup-dir DIR`, `--yes`, `--keep-bootloader`
(restore: not the boot area), and `--restart` (restore, firmware and bootloader:
start the unit once written). Changes are shown first
and need a typed `yes`, or `--yes`.

- Windows: `tugboat-flasher.exe info`; Windows asks for administrator rights the
  same way, or run it from an administrator prompt.
- macOS: `/Applications/Tugboat Flasher.app/Contents/MacOS/tugboat-flasher info`, from
  Terminal; it asks for the password the same way, or run it with `sudo`. Not
  over SSH: macOS asks about the removable volume only on the screen.
- Linux: `tugboat-flasher info`.

## Scripts

- `--dry-run` (restore, firmware, bootloader) shows what would change and writes nothing.
- `--json` (find, info) answers with one JSON object on standard output; everything else goes to standard error.
- Exit code: 0 done, 1 refused or failed, 3 `compare` found differences.
- `TUGFLASHER_SIM=FLASH.bin` puts a pretend unit in download mode, for the window too: `FLASH.bin` is a **copy** of a
  whole flash (a backup's `.bin`), and what is written goes to it. Real units are not looked for then. It answers the ROM's
  and the loader's commands; it does not run programs.
- [bench/](../bench/README.md) has tests for a real FM-1 built on these.

### macOS: one password for many commands

```sh
tugboat-flasher session start [--write] [--minutes 30]
tugboat-flasher session status
tugboat-flasher session stop
```

`session start` asks for the password once and keeps the USB access open for the commands that follow, until it has been
unused for that many minutes. Only your user can use it. Without `--write` it passes on nothing that erases or writes the
flash. (A program started with `run-ram` is code of its own and could: run only those you trust.) The window does not use
the session.

## Running your own program in RAM

`tugboat-flasher run-ram` is for developers: it uploads a program of your own to the
chip's RAM through download mode, starts it, and then talks to it. It is how
m-bootloader's flash loader is started, without Tugboat Flasher's own loader and
without any flash operation.

```sh
tugboat-flasher run-ram prog.bin --addr 0x01C28000 --call FC60 --call FC61 \
                  --read 0x01C28000:4096 -o ram.bin
```

- `IMAGE` is a flat binary linked for `--addr`, with its entry at the first
  byte, built like the flash loader (m-bootloader's `docs/SPEC.md` §10 gives
  the contract). `--addr` is hex and must be from `0x01C20000` to below
  `0x01C7FD80`: the flash loader's two 32 KiB slots, then the app slot from
  `0x01C30000`. The image must end by `0x01C7FD80`, where the retained area
  starts. It is refused otherwise, and also when it would overwrite an
  M-Flasher loader that is running: use the other slot, or for an image over 32
  KiB, switch the unit off and on in download mode first.
- `--call OPCODE` (16-bit hex, repeatable) sends the 16-byte command (the
  opcode, then `FF`s) and prints the program's 16-byte answer in hex; the
  program is expected to echo the opcode in the first two bytes. Flash erase
  and write, memory write and jump (`FB00`, `FB01`, `FB04`, `FB06`, `FB08`) are
  never sent.
- `--read ADDR:LEN -o OUT` reads `LEN` bytes (decimal or `0x` hex, at most 16
  MiB) from `ADDR` (hex) into `OUT`, with `FD61` commands of at most 4096
  bytes: `FD 61`, the address (big-endian u32), the length (u16), then `FF`s.
  The program has to implement `FD61`, sending the bytes with the ROM's send
  callback.
- `--device PATH` as for the other commands.

A program doesn't have to go back to the ROM. It can move to its own stack as
soon as it starts, turn off interrupts and the watchdog, and never return,
which is how m-bootloader's RAM stage runs. The ROM's USB service stops then,
before it answers the jump, so Tugboat Flasher says it can't confirm the start and
exits with success: go by what the unit does. `--call` and `--read` can't be
used with such a program, and asking for them gives an error.

This **runs arbitrary code on the chip**: only run programs you trust and
understand. It does not write to the flash itself, but a program of yours can
do anything the chip can. Nothing is kept: **switching the unit off and on
again returns it to normal**. It works whether or not Tugboat Flasher's loader was
started before, and does not start it.

## Slow USB ports

A full read takes about 1.2 s and a firmware install about 10 s. Some USB
controllers are much slower with the unit (all ports of AMD's 600-series
chipset controller, for example: about 4.5 s for a read). The log shows the
read speed and suggests another port when it is slow; a port at the back,
next to the video outputs, is often on a faster controller.
