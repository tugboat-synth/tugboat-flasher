//! The controller as another program uses it (`default-features = false`): a whole run on a pretend unit, which nothing
//! connects or writes to before it is told to.

use std::path::Path;
use std::time::{Duration, Instant};
use tugboat_flasher::controller::{AlertKind, Controller, FileKind, Mode, Phase, PlanKind, Shared};

fn until(c: &Controller, what: &str, f: impl Fn(&Shared) -> bool) -> Shared {
    let start = Instant::now();
    loop {
        let s = c.snapshot();
        if !s.busy && !s.picking && f(&s) {
            return s;
        }
        assert!(start.elapsed() < Duration::from_secs(30), "{what}: {:?}, {:?}, {:?}", s.phase, s.alert, s.plan);
        std::thread::sleep(Duration::from_millis(10));
    }
}

/// Long enough for the scan (every 1.5 s) and any work to have happened.
fn settle(c: &Controller) -> Shared {
    std::thread::sleep(Duration::from_millis(3500));
    until(c, "settling", |_| true)
}

#[test]
fn a_program_with_its_own_window() {
    let dir = std::env::temp_dir().join(format!("tugboat-flasher-controller-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let unit = dir.join("unit.bin");
    let flash = |p: &Path| std::fs::read(p).unwrap();
    let before: Vec<u8> = (0..0x10_0000usize).map(|i| if i / 0x1000 == 0x50 { i as u8 } else { 0xFF }).collect();
    std::fs::write(&unit, &before).unwrap();
    // SAFETY: the only test of this process, before its first thread
    unsafe { std::env::set_var("TUGFLASHER_SIM", &unit) };

    let (repaint, repaints) = std::sync::mpsc::channel();
    let c = Controller::manual(move || { let _ = repaint.send(()); });
    until(&c, "the unit is found", |s| s.found.is_some());
    let s = settle(&c);
    assert!(s.device.is_none() && s.phase == Phase::Waiting, "connected without being told to");
    assert!(repaints.try_recv().is_ok());

    c.connect_found();
    until(&c, "connecting", |s| s.phase == Phase::Ready && s.device.is_some());

    c.select_mode(Mode::Backup);
    until(&c, "planning the backup", |s| s.plan.as_ref().is_some_and(|p| p.kind == PlanKind::Backup));
    let backup = dir.join("backup.bin");
    c.save_backup_to(backup.clone());
    let s = until(&c, "the backup", |s| s.phase == Phase::Done);
    assert_eq!(s.manual_backup.as_deref(), Some(backup.as_path()));
    assert_eq!(flash(&backup), before);

    let mut after = before.clone();
    after[0x5_0010] ^= 0x55;
    let other = dir.join("other.bin");
    std::fs::write(&other, &after).unwrap();
    c.select_mode(Mode::Restore);
    until(&c, "asking for the backup to restore", |s| s.plan.as_ref().is_some_and(|p| p.kind == PlanKind::Need));
    c.choose_path(FileKind::Restore, other);
    let s = until(&c, "planning the restore", |s| s.plan.as_ref().is_some_and(|p| p.ready && p.kind == PlanKind::Write));
    assert_eq!(s.plan.as_ref().unwrap().count, 1);

    // a plan that is not the one on the screen is not written
    c.confirm_plan(s.plan_id - 1);
    let s = settle(&c);
    assert_eq!((s.phase, flash(&unit) == before), (Phase::Ready, true));
    assert!(s.recovery_name.is_none());

    c.confirm_plan(s.plan_id);
    let s = until(&c, "writing", |s| s.phase == Phase::Done);
    assert!(matches!(s.alert, Some((AlertKind::Done, _))), "{:?}", s.alert);
    assert_eq!(flash(&unit), after);
    let recovery = s.backup_dir.join(s.recovery_name.expect("a backup before the first write"));
    assert_eq!(flash(&recovery), before);

    // this flash has no bootloader: once restarted, the unit would not come back
    c.restart();
    let s = settle(&c);
    assert!(s.device.is_some() && matches!(&s.alert, Some((AlertKind::Refused, t)) if t.contains("bootloader")), "{:?}", s.alert);
    std::fs::remove_dir_all(dir).unwrap();
}
