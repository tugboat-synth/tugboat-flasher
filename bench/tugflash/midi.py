# SPDX-License-Identifier: MIT
"""USB MIDI for the flasher, macOS (CoreMIDI through ctypes): find a port by name, send a message, collect the SysEx."""
import ctypes as C
import queue
import struct
import sys
import time

READ = C.CFUNCTYPE(None, C.c_void_p, C.c_void_p, C.c_void_p)


class Midi:
    def __init__(self):
        if sys.platform != "darwin":
            raise SystemExit("a real FM-1 is reached from macOS only (tugflash/midi.py)")
        self.cm = C.CDLL("/System/Library/Frameworks/CoreMIDI.framework/CoreMIDI")
        self.cf = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        cf, cm = self.cf, self.cm
        cf.CFStringCreateWithCString.restype = C.c_void_p
        cf.CFStringCreateWithCString.argtypes = [C.c_void_p, C.c_char_p, C.c_uint32]
        cf.CFStringGetCString.argtypes = [C.c_void_p, C.c_char_p, C.c_long, C.c_uint32]
        cf.CFRelease.argtypes = [C.c_void_p]
        cf.CFRunLoopRunInMode.argtypes = [C.c_void_p, C.c_double, C.c_ubyte]
        self.mode = C.c_void_p.in_dll(cf, "kCFRunLoopDefaultMode")
        self.name_key = C.c_void_p.in_dll(cm, "kMIDIPropertyDisplayName")
        cm.MIDIGetNumberOfSources.restype = cm.MIDIGetNumberOfDestinations.restype = C.c_ulong
        cm.MIDIGetSource.argtypes = cm.MIDIGetDestination.argtypes = [C.c_ulong]
        cm.MIDIGetSource.restype = cm.MIDIGetDestination.restype = C.c_uint32
        cm.MIDIObjectGetStringProperty.argtypes = [C.c_uint32, C.c_void_p, C.POINTER(C.c_void_p)]
        cm.MIDIClientCreate.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p, C.POINTER(C.c_uint32)]
        cm.MIDIInputPortCreate.argtypes = [C.c_uint32, C.c_void_p, READ, C.c_void_p, C.POINTER(C.c_uint32)]
        cm.MIDIOutputPortCreate.argtypes = [C.c_uint32, C.c_void_p, C.POINTER(C.c_uint32)]
        cm.MIDIPortConnectSource.argtypes = [C.c_uint32, C.c_uint32, C.c_void_p]
        cm.MIDIPortDisconnectSource.argtypes = [C.c_uint32, C.c_uint32]
        cm.MIDIPortDispose.argtypes = [C.c_uint32]
        cm.MIDISend.argtypes = [C.c_uint32, C.c_uint32, C.c_void_p]
        self.client = C.c_uint32()
        self._ok(cm.MIDIClientCreate(self._str("tugboat-flasher"), None, None, C.byref(self.client)))

    @staticmethod
    def _ok(rc):
        if rc:
            raise OSError(f"CoreMIDI: {rc}")

    def _str(self, s):
        return self.cf.CFStringCreateWithCString(None, s.encode(), 0x08000100)

    def _name(self, obj):
        ref, buf = C.c_void_p(), C.create_string_buffer(256)
        if self.cm.MIDIObjectGetStringProperty(obj, self.name_key, C.byref(ref)):
            return ""
        self.cf.CFStringGetCString(ref, buf, 256, 0x08000100)
        self.cf.CFRelease(ref)
        return buf.value.decode(errors="replace")

    def ports(self):
        """[(name, source, destination)] of the ports with both directions; the run loop first, or the list stays old."""
        self.cf.CFRunLoopRunInMode(self.mode, 0.05, 0)
        dst = {self._name(d): d for d in map(self.cm.MIDIGetDestination, range(self.cm.MIDIGetNumberOfDestinations()))}
        src = [(self._name(s), s) for s in map(self.cm.MIDIGetSource, range(self.cm.MIDIGetNumberOfSources()))]
        return [(n, s, dst[n]) for n, s in src if n in dst]

    def wait(self, match, seconds):
        end = time.monotonic() + seconds
        while True:
            for p in self.ports():
                if match(p[0]):
                    return self.open(p)
            if time.monotonic() >= end:
                return None
            time.sleep(0.2)

    def open(self, port):
        return Port(self, *port)


class Port:
    def __init__(self, midi, name, src, dst):
        self.midi, self.name, self.src, self.dst = midi, name, src, dst
        self.q, self.part = queue.Queue(), None
        self.inp, self.out = C.c_uint32(), C.c_uint32()
        self.cb = READ(self._read)
        midi._ok(midi.cm.MIDIInputPortCreate(midi.client, midi._str("in"), self.cb, None, C.byref(self.inp)))
        midi._ok(midi.cm.MIDIOutputPortCreate(midi.client, midi._str("out"), C.byref(self.out)))
        midi._ok(midi.cm.MIDIPortConnectSource(self.inp, src, None))
        time.sleep(0.5)                              # a message sent at once after this got no answer

    def _read(self, lst, _ref, _src):
        n, at = C.c_uint32.from_address(lst).value, lst + 4
        for _ in range(n):
            size = C.c_uint16.from_address(at + 8).value
            for b in C.string_at(at + 10, size):
                if b == 0xF0:
                    self.part = bytearray([b])
                elif self.part is not None and (b < 0x80 or b == 0xF7):
                    self.part.append(b)
                    if b == 0xF7:
                        self.q.put(bytes(self.part))
                        self.part = None
            at = (at + 10 + size + 3) & ~3

    def send(self, data):
        # one packet; CoreMIDI copies it
        buf = C.create_string_buffer(struct.pack("<IQH", 1, 0, len(data)) + data)
        self.midi._ok(self.midi.cm.MIDISend(self.out, self.dst, buf))

    def recv(self, seconds):
        try:
            return self.q.get(timeout=max(seconds, 0.001))
        except queue.Empty:
            return None

    def drain(self):
        while self.recv(0.001):
            pass

    def close(self):
        self.midi.cm.MIDIPortDisconnectSource(self.inp, self.src)
        self.midi.cm.MIDIPortDispose(self.inp)
        self.midi.cm.MIDIPortDispose(self.out)
