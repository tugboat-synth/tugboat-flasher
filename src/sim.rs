//! A pretend unit, for scripts and for trying the program without one: `TUGFLASHER_SIM=FLASH.bin` makes a whole flash
//! (a copy of a backup's .bin) the unit in download mode. What is written goes to that file. The ROM's and the loader's
//! commands are answered as the real ones do; a program sent to RAM is not run, the unit just goes away.

use super::{Data, Scsi, ScsiError};
use crate::boards::CHIP_KEY;
use crate::formats::{crc16, crc32};
use crate::jl::crc_cipher;
use std::io::{Seek, SeekFrom, Write};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};

const SIZE: usize = 0x10_0000;
/// Left download mode (`restart`).
static GONE: AtomicBool = AtomicBool::new(false);

/// The file, if this run is on a pretend unit.
pub fn file() -> Option<PathBuf> {
    std::env::var_os("TUGFLASHER_SIM").filter(|v| !v.is_empty()).map(PathBuf::from)
}

pub fn devices(file: PathBuf) -> Vec<(String, String)> {
    if GONE.load(Ordering::Relaxed) { vec![] } else { vec![(file.display().to_string(), "SIMULATED, not a real unit".into())] }
}

pub struct Sim {
    file: std::fs::File,
    flash: Vec<u8>,
    /// What was sent to RAM since the last jump, unscrambled.
    ram: Vec<u8>,
    /// The running loader's version and address.
    loader: Option<([u8; 3], u32)>,
}

impl Sim {
    pub fn open(path: PathBuf) -> Result<Sim, ScsiError> {
        let fail = |e: String| ScsiError::Failed(format!("the simulated unit {}: {e}", path.display()));
        let flash = std::fs::read(&path).map_err(|e| fail(e.to_string()))?;
        if flash.len() != SIZE {
            return Err(fail(format!("a whole flash of {SIZE} bytes is wanted, this has {}", flash.len())));
        }
        let file = std::fs::OpenOptions::new().write(true).open(&path).map_err(|e| fail(e.to_string()))?;
        Ok(Sim { file, flash, ram: vec![], loader: None })
    }

    fn change(&mut self, at: usize, n: usize, f: impl Fn(usize, u8) -> u8) -> Result<(), ScsiError> {
        let end = at.checked_add(n).filter(|&e| e <= SIZE).ok_or_else(|| refused("outside the flash"))?;
        for (i, b) in self.flash[at..end].iter_mut().enumerate() {
            *b = f(i, *b);
        }
        self.file.seek(SeekFrom::Start(at as u64)).and_then(|_| self.file.write_all(&self.flash[at..end]))
            .map_err(|e| ScsiError::Failed(format!("the simulated flash: {e}")))
    }
}

fn refused(why: &str) -> ScsiError {
    ScsiError::Refused(format!("simulated unit: {why}"))
}

impl Scsi for Sim {
    fn execute(&mut self, cdb: &[u8], data: Data) -> Result<usize, ScsiError> {
        if GONE.load(Ordering::Relaxed) {
            return Err(ScsiError::Failed("the simulated unit left download mode".into()));
        }
        let long = |i: usize| u32::from_be_bytes([cdb[i], cdb[i + 1], cdb[i + 2], cdb[i + 3]]);
        let short = |i: usize| u16::from_be_bytes([cdb[i], cdb[i + 1]]) as usize;
        let op = u16::from_be_bytes([cdb[0], cdb[1]]);
        match data {
            Data::None => Ok(0),
            Data::In(b) if cdb[0] == 0x12 => {
                b.fill(b' ');
                b[8..12].copy_from_slice(b"WL82");
                b[16..25].copy_from_slice(b"UBOOT1.00");
                Ok(b.len())
            }
            _ if cdb.len() != 16 => Err(refused("not one of its commands")),
            Data::Out(d) => {
                if matches!(op, 0xFB04 | 0xFB06) && (short(6) != d.len() || u16::from_le_bytes([cdb[9], cdb[10]]) != crc16(d)) {
                    return Err(refused("the data's length or checksum is wrong"));
                }
                match op {
                    0xFB06 => self.ram.extend(crc_cipher(d, 0xFFFF_FFFF)),
                    // programming only clears bits, as flash does
                    0xFB04 if self.loader.is_some() => self.change(long(2) as usize, d.len(), |i, was| was & d[i])?,
                    0xFC44 if self.loader.is_some() => {}
                    _ => return Err(refused(&format!("command 0x{op:04x} is not known"))),
                }
                Ok(d.len())
            }
            Data::In(b) => {
                if op == 0xFB08 {
                    let ram = std::mem::take(&mut self.ram);
                    let Some(at) = ram.windows(4).position(|w| w == b"MFLR").filter(|at| at + 7 <= ram.len()) else {
                        GONE.store(true, Ordering::Relaxed);
                        return Err(ScsiError::Failed("the simulated unit left download mode".into()));
                    };
                    self.loader = Some((ram[at + 4..at + 7].try_into().unwrap(), long(2)));
                }
                let Some((version, loader_at)) = self.loader else {
                    return Err(refused(&format!("command 0x{op:04x} is not known without a loader")));
                };
                if op == 0xFD05 {
                    let (at, n) = (long(2) as usize, short(6));
                    let part = self.flash.get(at..at + n).filter(|p| p.len() == b.len()).ok_or_else(|| refused("outside the flash"))?;
                    b.copy_from_slice(part);
                    return Ok(n);
                }
                if b.len() != 16 {
                    return Err(refused("answers are 16 bytes"));
                }
                b.fill(0);
                b[..2].copy_from_slice(&cdb[..2]);
                match op {
                    0xFB08 | 0xFC43 | 0xFC45 | 0xFC46 => {}
                    0xFB00 | 0xFB01 => {
                        let n = if op == 0xFB00 { 0x1_0000 } else { 0x1000 };
                        self.change(long(2) as usize / n * n, n, |_, _| 0xFF)?;
                    }
                    0xFC09 => {
                        let key = crc_cipher(&CHIP_KEY.to_le_bytes(), 0xFFFF_FFFF);
                        (b[7], b[6]) = (key[0], key[1]);
                    }
                    0xFC0A => b[4..8].copy_from_slice(&0x85_6014u32.to_le_bytes()),
                    0xFC14 => b[2..6].copy_from_slice(&4096u32.to_be_bytes()),
                    0xFC40 => {
                        b[2..6].copy_from_slice(b"MFLR");
                        b[6..9].copy_from_slice(&version);
                        b[10..14].copy_from_slice(&loader_at.to_be_bytes());
                    }
                    0xFC41 => {
                        let (at, n) = (long(2) as usize, long(6) as usize);
                        let part = self.flash.get(at..at.saturating_add(n)).ok_or_else(|| refused("outside the flash"))?;
                        b[2..6].copy_from_slice(&crc32(part).to_be_bytes());
                    }
                    0xFC42 => b[2..10].copy_from_slice(b"SIMULATE"),
                    _ => return Err(refused(&format!("command 0x{op:04x} is not known"))),
                }
                Ok(16)
            }
        }
    }
}

/// The unit behind the program: a real one, or the pretend one.
pub enum Device {
    Real(super::imp::Device),
    Sim(Box<Sim>),
}

impl Device {
    pub fn open(path: &str) -> Result<Device, ScsiError> {
        match file() {
            Some(f) => Ok(Device::Sim(Box::new(Sim::open(f)?))),
            None => Ok(Device::Real(super::imp::Device::open(path)?)),
        }
    }
}

impl Scsi for Device {
    fn execute(&mut self, cdb: &[u8], data: Data) -> Result<usize, ScsiError> {
        match self {
            Device::Real(d) => d.execute(cdb, data),
            Device::Sim(d) => d.execute(cdb, data),
        }
    }
}

/// The units in download mode; with a pretend one, only that.
pub fn find_devices() -> Vec<(String, String)> {
    match file() {
        Some(f) => devices(f),
        None => super::imp::find_devices(),
    }
}
