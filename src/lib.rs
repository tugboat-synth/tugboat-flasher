//! Everything Tugboat Flasher does, for its own program (main.rs) and for others that flash a unit: the Tugboat Editor
//! app uses the controller without this window (`default-features = false`).

pub mod boards;
pub mod cli;
pub mod controller;
pub mod firmware;
#[cfg(feature = "window")]
mod fonts;
pub mod formats;
pub mod jl;
pub mod midi;
pub mod ops;
pub mod scsi;
pub mod sectormap;
#[cfg(test)]
mod tests;
#[cfg(feature = "window")]
pub mod ui;

/// Runs this process as the administrator helper, if it was started as one: its exit code. To reach the unit, the
/// program starts its own executable again with these arguments, so every program that uses the controller calls this
/// first in its main().
pub fn helper(args: &[String]) -> Option<i32> {
    match args.first()?.as_str() {
        // macOS: the root helper the app starts to reach the unit
        #[cfg(target_os = "macos")]
        scsi::macos::USB_HELPER => Some(scsi::macos::usb_helper()),
        #[cfg(target_os = "macos")]
        scsi::macos::session::USB_SESSION => Some(scsi::macos::session::keep(args)),
        // Windows: the administrator helper the app starts to reach the unit
        #[cfg(windows)]
        scsi::helper::SCSI_HELPER => Some(scsi::helper::scsi_helper(args)),
        _ => None,
    }
}
