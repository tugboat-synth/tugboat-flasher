# SPDX-License-Identifier: MIT
"""Starts helper.py as root after macOS's password window, and stays as its parent until it ends.
macOS lets a root process use the FM-1 (to it a removable disk) only when it descends from a process of the user's, started
this way: osascript's administrator privileges and launchd jobs are refused without asking (M-Flasher's src/macos.rs).
  keeper.py PROMPT PROGRAM ARGUMENT...      (its output, and the program's, is the log)"""
import ctypes as C
import sys


class Item(C.Structure):
    _fields_ = [("name", C.c_char_p), ("length", C.c_size_t), ("value", C.c_void_p), ("flags", C.c_uint32)]


class Items(C.Structure):
    _fields_ = [("count", C.c_uint32), ("items", C.POINTER(Item))]


def main():
    prompt, argv = sys.argv[1].encode(), [a.encode() for a in sys.argv[2:]]
    sec = C.CDLL("/System/Library/Frameworks/Security.framework/Security")
    libc = C.CDLL(None)
    sec.AuthorizationCreate.argtypes = [C.c_void_p, C.c_void_p, C.c_uint32, C.POINTER(C.c_void_p)]
    sec.AuthorizationCopyRights.argtypes = [C.c_void_p, C.POINTER(Items), C.POINTER(Items), C.c_uint32, C.c_void_p]
    sec.AuthorizationFree.argtypes = [C.c_void_p, C.c_uint32]
    run = sec.AuthorizationExecuteWithPrivileges
    run.argtypes = [C.c_void_p, C.c_char_p, C.c_uint32, C.POINTER(C.c_char_p), C.POINTER(C.c_void_p)]
    libc.fgets.argtypes, libc.fgets.restype = [C.c_char_p, C.c_int, C.c_void_p], C.c_void_p
    auth, pipe = C.c_void_p(), C.c_void_p()
    if sec.AuthorizationCreate(None, None, 0, C.byref(auth)):
        return "no authorization"
    right = Item(b"system.privilege.admin", 0, None, 0)
    text = C.create_string_buffer(prompt)
    say = Item(b"prompt", len(prompt), C.cast(text, C.c_void_p), 0)
    # interaction allowed, extend rights, preauthorize
    rc = sec.AuthorizationCopyRights(auth, C.byref(Items(1, C.pointer(right))), C.byref(Items(1, C.pointer(say))), 1 | 2 | 16, None)
    if rc == 0:
        args = (C.c_char_p * len(argv))(*argv[1:], None)
        rc = run(auth, argv[0], 0, args, C.byref(pipe))
    sec.AuthorizationFree(auth, 0)
    if rc or not pipe:
        return f"refused ({rc})"
    line = C.create_string_buffer(4096)
    while libc.fgets(line, 4096, pipe):
        print(line.value.decode(errors="replace"), end="", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
