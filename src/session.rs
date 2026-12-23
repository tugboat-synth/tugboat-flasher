//! macOS: one password for many commands. `tugboat-flasher session start` keeps a root helper (macos.rs) open and
//! lends it to the command line over a socket only this user can open, so that scripts can run command after command.
//! The window has a helper of its own and does not use this.
//!
//! A session without --write passes on no command that erases or writes flash. (A program run in RAM is code of its
//! own, and could: run only those you trust.)

use super::{CLOSE, EXECUTE, Helper, REFUSED, Stream};
use std::io::{Read, Write};
use std::os::fd::AsRawFd;
use std::os::unix::fs::{DirBuilderExt, PermissionsExt};
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::{Path, PathBuf};
use std::time::Duration;

/// `tugboat-flasher --usb-session SOCKET MINUTES read|write`: the process that keeps it.
pub const USB_SESSION: &str = "--usb-session";

const STATUS: u8 = 10;
const STOP: u8 = 11;
/// Longer than any request the program makes (a 1 MiB flash is sent in blocks).
const MAX_REQUEST: usize = 4 << 20;

pub fn socket_path() -> Option<PathBuf> {
    Some(PathBuf::from(std::env::var_os("HOME")?).join("Library/Application Support/Tugboat Flasher/session.sock"))
}

/// The running session, if there is one.
pub fn connect() -> Option<UnixStream> {
    let s = UnixStream::connect(socket_path()?).ok()?;
    same_user(&s).then_some(s)
}

fn same_user(s: &UnixStream) -> bool {
    let (mut uid, mut gid) = (0, 0);
    // SAFETY: a connected socket and two valid pointers
    unsafe { libc::getpeereid(s.as_raw_fd(), &mut uid, &mut gid) == 0 && uid == libc::getuid() }
}

/// Whether a session that only reads passes on this request.
fn reads_only(request: &[u8]) -> bool {
    if request.first() != Some(&EXECUTE) {
        return true;
    }
    match (request.get(1), request.get(2), request.get(3)) {
        // the ROM's memory write and jump, which start the flash loader; every other FBxx erases or writes
        (Some(16), Some(0xFB), Some(op)) => matches!(op, 0x06 | 0x08),
        // answers, reads, CRCs, the unit's display
        (Some(16), Some(0xFC | 0xFD), Some(_)) => true,
        // TEST UNIT READY, REQUEST SENSE, INQUIRY, CAPACITY: no standard writes
        (Some(_), Some(0x00 | 0x03 | 0x12 | 0x25), _) => true,
        _ => false,
    }
}

fn frame(s: &mut UnixStream) -> Option<Vec<u8>> {
    let mut len = [0u8; 4];
    s.read_exact(&mut len).ok()?;
    let n = u32::from_le_bytes(len) as usize;
    if n == 0 || n > MAX_REQUEST {
        return None;
    }
    let mut request = vec![0; n];
    s.read_exact(&mut request).ok()?;
    Some(request)
}

fn reply(s: &mut UnixStream, status: u8, payload: &[u8]) -> bool {
    let mut f = vec![status];
    f.extend((payload.len() as u32).to_le_bytes());
    f.extend(payload);
    s.write_all(&f).is_ok()
}

/// One command after another, until none came for `idle`, STOP, or the helper is gone.
fn serve(listener: &UnixListener, helper: &mut Helper, write: bool, idle: Duration) {
    loop {
        let mut p = libc::pollfd { fd: listener.as_raw_fd(), events: libc::POLLIN, revents: 0 };
        // SAFETY: one valid pollfd
        match unsafe { libc::poll(&mut p, 1, idle.as_millis().min(i32::MAX as u128) as i32) } {
            0 => return,
            n if n < 0 => continue, // a signal
            _ => {}
        }
        let Ok((mut c, _)) = listener.accept() else { continue };
        if !same_user(&c) {
            continue;
        }
        // (a command that hangs with the unit open must not keep the session for ever)
        let _ = c.set_read_timeout(Some(idle));
        while let Some(request) = frame(&mut c) {
            let sent = match request[0] {
                STATUS => reply(&mut c, super::OK, if write { b"write" } else { b"read" }),
                STOP => {
                    reply(&mut c, super::OK, b"");
                    return;
                }
                _ if !write && !reads_only(&request) => {
                    reply(&mut c, REFUSED, b"this session only reads: start one with `session start --write`")
                }
                _ => match helper.call(&request) {
                    Ok((status, payload)) => reply(&mut c, status, &payload),
                    Err(_) => return,
                },
            };
            if !sent {
                break;
            }
        }
        // whatever the command left open
        if helper.call(&[CLOSE]).is_err() {
            return;
        }
    }
}

fn listen(path: &Path) -> std::io::Result<UnixListener> {
    if let Some(dir) = path.parent() {
        std::fs::DirBuilder::new().recursive(true).mode(0o700).create(dir)?;
    }
    // one left by a session that did not end by itself (a running one was looked for before)
    let _ = std::fs::remove_file(path);
    let l = UnixListener::bind(path)?;
    std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o600))?;
    Ok(l)
}

/// The keeper: asks for the password, then serves. The exit code.
pub fn keep(args: &[String]) -> i32 {
    let [_, path, minutes, mode] = args else { return 2 };
    let (path, Ok(minutes)) = (Path::new(path), minutes.parse::<u64>()) else { return 2 };
    let mut helper = match Helper::start() {
        Ok(h) => h,
        Err(e) => {
            eprintln!("{e}");
            return 1;
        }
    };
    let listener = match listen(path) {
        Ok(l) => l,
        Err(e) => {
            eprintln!("{}: {e}", path.display());
            return 1;
        }
    };
    serve(&listener, &mut helper, mode == "write", Duration::from_secs(minutes * 60));
    let _ = std::fs::remove_file(path);
    0
}

/// `session start [--write] [--minutes N] | status | stop`
pub fn command(what: &str, write: bool, minutes: u64) -> Result<String, String> {
    let ask = |op: u8| -> Option<String> {
        let mut h = Helper { pipe: Box::new(connect()?) as Box<dyn Stream> };
        h.call(&[op]).ok().map(|(_, p)| String::from_utf8_lossy(&p).into_owned())
    };
    let state = || ask(STATUS).map(|m| if m == "write" { "session: may write the flash" } else { "session: reading only" });
    match what {
        "status" => Ok(state().unwrap_or("no session").into()),
        "stop" => Ok(ask(STOP).map_or("no session", |_| "session ended").into()),
        "start" => {
            if let Some(s) = state() {
                return Err(format!("there is one already ({s}): end it first with `session stop`"));
            }
            let path = socket_path().ok_or("HOME is not set")?;
            let exe = std::env::current_exe().map_err(|e| e.to_string())?;
            use std::os::unix::process::CommandExt;
            use std::process::{Command, Stdio};
            let mut c = Command::new(exe);
            c.arg(USB_SESSION).arg(&path).arg(minutes.to_string()).arg(if write { "write" } else { "read" });
            c.current_dir("/").stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::piped());
            // SAFETY: setsid is async-signal-safe; the keeper outlives this command and its terminal
            unsafe {
                c.pre_exec(|| {
                    libc::setsid();
                    Ok(())
                });
            }
            let mut child = c.spawn().map_err(|e| e.to_string())?;
            loop {
                if let Some(s) = state() {
                    return Ok(s.into());
                }
                if child.try_wait().map_err(|e| e.to_string())?.is_some() {
                    let mut why = String::new();
                    if let Some(mut e) = child.stderr.take() {
                        let _ = e.read_to_string(&mut why);
                    }
                    return Err(format!("no session: {}", why.trim()));
                }
                std::thread::sleep(Duration::from_millis(200));
            }
        }
        _ => Err("session start [--write] [--minutes N] | status | stop".into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn execute(op: u16) -> Vec<u8> {
        let mut r = vec![EXECUTE, 16];
        r.extend(op.to_be_bytes());
        r.resize(23, 0);
        r
    }

    /// A session with a pretend root helper that answers with the request; what reached the helper.
    fn session(write: bool, idle: u64, f: impl FnOnce(&Path)) -> Vec<Vec<u8>> {
        static N: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
        let n = N.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let path = std::env::temp_dir().join(format!("tugses-{}-{n}/s", std::process::id()));
        let (near, mut far) = UnixStream::pair().unwrap();
        let root = std::thread::spawn(move || {
            let mut seen = vec![];
            while let Some(r) = frame(&mut far) {
                reply(&mut far, super::super::OK, &r);
                seen.push(r);
            }
            seen
        });
        let l = listen(&path).unwrap();
        assert_eq!(std::fs::metadata(&path).unwrap().permissions().mode() & 0o777, 0o600);
        let keeper = std::thread::spawn(move || {
            serve(&l, &mut Helper { pipe: Box::new(near) }, write, Duration::from_millis(idle));
        });
        f(&path);
        keeper.join().unwrap();
        std::fs::remove_dir_all(path.parent().unwrap()).unwrap();
        root.join().unwrap()
    }

    fn client(path: &Path) -> Helper {
        Helper { pipe: Box::new(UnixStream::connect(path).unwrap()) }
    }

    #[test]
    fn a_reading_session_passes_on_no_write() {
        let seen = session(false, 60_000, |path| {
            let mut c = client(path);
            assert_eq!(c.call(&[STATUS]).unwrap().1, b"read");
            for op in 0xFB00..=0xFBFFu16 {
                let status = c.call(&execute(op)).unwrap().0;
                assert_eq!(status == super::super::OK, matches!(op, 0xFB06 | 0xFB08), "{op:04X}");
            }
            for op in [0xFC40, 0xFC09, 0xFD05, 0xFD61] {
                assert_eq!(c.call(&execute(op)).unwrap().0, super::super::OK);
            }
            // SCSI's own WRITE (10), and a cut request
            assert_eq!(c.call(&[EXECUTE, 10, 0x2A, 0, 0, 0]).unwrap().0, REFUSED);
            assert_eq!(c.call(&[EXECUTE]).unwrap().0, REFUSED);
            drop(c);
            // the next command, after one that went away without closing the unit
            assert_eq!(client(path).call(&[STOP]).unwrap().0, super::super::OK);
        });
        assert_eq!(seen.len(), 2 + 4 + 1);
        assert_eq!(seen.last().unwrap(), &[CLOSE]);
    }

    #[test]
    fn a_writing_session_passes_on_everything() {
        let seen = session(true, 60_000, |path| {
            let mut c = client(path);
            assert_eq!(c.call(&[STATUS]).unwrap().1, b"write");
            assert_eq!(c.call(&execute(0xFB04)).unwrap(), (super::super::OK, execute(0xFB04)));
            c.call(&[STOP]).unwrap();
        });
        assert_eq!(seen, [execute(0xFB04)]);
    }

    #[test]
    fn a_session_ends_when_unused() {
        let t = std::time::Instant::now();
        session(false, 150, |_| {});
        assert!(t.elapsed() < Duration::from_secs(5));
    }

    #[test]
    fn a_wrong_length_ends_the_connection_not_the_session() {
        session(false, 60_000, |path| {
            let mut s = UnixStream::connect(path).unwrap();
            s.write_all(&u32::MAX.to_le_bytes()).unwrap();
            assert_eq!(s.read(&mut [0; 1]).unwrap(), 0);
            client(path).call(&[STOP]).unwrap();
        });
    }
}
