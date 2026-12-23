// SPDX-License-Identifier: MIT
// From a note sent to its sound, over USB and Bluetooth in turns, heard through the FM-1's own USB audio input.
// Usage: latency AUDIO-DEVICE USB-PORT BLUETOOTH-PORT NOTES [CHANNEL NOTE]
import AVFoundation
import CoreAudio
import CoreMIDI
import Foundation
let lock = NSLock()
setvbuf(stdout, nil, _IOLBF, 0)
let a = CommandLine.arguments, count = Int(a[4])!, ch = a.count > 5 ? UInt8(a[5])! - 1 : 9, key = a.count > 6 ? UInt8(a[6])! : 37
var tb = mach_timebase_info(); mach_timebase_info(&tb)
func ms(_ t: UInt64) -> Double { Double(t) * Double(tb.numer) / Double(tb.denom) / 1e6 }
func str(_ o: MIDIObjectRef) -> String { var n: Unmanaged<CFString>?; MIDIObjectGetStringProperty(o, kMIDIPropertyDisplayName, &n); return (n?.takeRetainedValue() as String?) ?? "" }
let gate = DispatchSemaphore(value: 0); var allowed = false
AVCaptureDevice.requestAccess(for: .audio) { allowed = $0; gate.signal() }
gate.wait(); if !allowed { print("the microphone permission is off: no sound input"); exit(3) }
func devices() -> [AudioDeviceID] {
    var p = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyDevices, mScope: kAudioObjectPropertyScopeGlobal, mElement: 0), n: UInt32 = 0
    AudioObjectGetPropertyDataSize(AudioObjectID(kAudioObjectSystemObject), &p, 0, nil, &n)
    var d = [AudioDeviceID](repeating: 0, count: Int(n) / 4); AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &p, 0, nil, &n, &d); return d
}
func devName(_ d: AudioDeviceID) -> String {
    var p = AudioObjectPropertyAddress(mSelector: kAudioObjectPropertyName, mScope: kAudioObjectPropertyScopeGlobal, mElement: 0), s: Unmanaged<CFString>?, n = UInt32(8)
    AudioObjectGetPropertyData(d, &p, 0, nil, &n, &s); return (s?.takeRetainedValue() as String?) ?? ""
}
guard let dev = devices().first(where: { devName($0).lowercased().hasPrefix(a[1].lowercased()) }) else { print("no sound input: \(devices().map(devName))"); exit(2) }
var client = MIDIClientRef(), out = MIDIPortRef()
MIDIClientCreate("latency" as CFString, nil, nil, &client); MIDIOutputPortCreate(client, "out" as CFString, &out)
var ends: [MIDIEndpointRef] = []
for want in [a[2], a[3]] {
    guard let e = (0..<MIDIGetNumberOfDestinations()).map(MIDIGetDestination).first(where: { str($0).hasPrefix(want) }) else { print("no MIDI port \(want)"); exit(2) }
    ends.append(e)
}
func send(_ e: MIDIEndpointRef, _ b: [UInt8]) { var l = MIDIPacketList(); let p = MIDIPacketListInit(&l); _ = MIDIPacketListAdd(&l, 1024, p, 0, b.count, b); MIDISend(out, e, &l) }
let rate = 48000.0, cap = Int(rate) * 200
let buf = UnsafeMutablePointer<Float>.allocate(capacity: cap); var got = 0, stamps: [(Int, Double)] = []; stamps.reserveCapacity(50000)
var proc: AudioDeviceIOProcID?
AudioDeviceCreateIOProcIDWithBlock(&proc, dev, nil) { _, input, t, _, _ in
    let l = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: input)); guard let b = l.first, let d = b.mData?.assumingMemoryBound(to: Float.self) else { return }
    let c = Int(b.mNumberChannels), n = Int(b.mDataByteSize) / 4 / c; if got + n > cap { return }
    stamps.append((got, ms(t.pointee.mHostTime))); for i in 0..<n { buf[got + i] = d[i * c] }; got += n
}
AudioDeviceStart(dev, proc); Thread.sleep(forTimeInterval: 1)
var sent: [(Int, Double)] = []; var g = SystemRandomNumberGenerator()
for i in 0..<count {
    let k = i % 2; sent.append((k, ms(mach_absolute_time()))); send(ends[k], [0x90 | ch, key, 110]); Thread.sleep(forTimeInterval: 0.03); send(ends[k], [0x80 | ch, key, 0])
    Thread.sleep(forTimeInterval: Double.random(in: 0.24...0.30, using: &g))
}
Thread.sleep(forTimeInterval: 0.3); AudioDeviceStop(dev, proc)
if stamps.count < 2 { print("no sound came in"); exit(4) }
let r = Double(stamps.last!.0 - stamps[0].0) / (stamps.last!.1 - stamps[0].1)          // samples a ms
let peak = (0..<got).map { abs(buf[$0]) }.max()!; print(String(format: "%d samples, %.2f kHz, peak %.3f", got, r, peak))
if let f = ProcessInfo.processInfo.environment["LATENCY_RAW"] {
    try! Data(bytes: buf, count: got * 4).write(to: URL(fileURLWithPath: f + ".f32"))
    try! sent.map { "\($0.0) \(at($0.1))" }.joined(separator: "\n").write(toFile: f + ".txt", atomically: true, encoding: .utf8)
}
func at(_ t: Double) -> Double { let s = stamps.last { $0.1 <= t } ?? stamps[0]; return Double(s.0) + (t - s.1) * r }
// the average tick, aligned again and again; each note then lies where it matches that best
let W = 960, R0 = 3360; var tpl = [Float](repeating: 0, count: W), pos = sent.map { Int(at($0.1)) + 960 }
func score(_ i: Int) -> Float { var x: Float = 0, e: Float = 1e-6; for k in 0..<W { x += buf[i + k] * tpl[k]; e += buf[i + k] * buf[i + k] }; return x / e.squareRoot() }
let loud = sent.indices.map { n -> Int in let a = Int(at(sent[n].1)); let m = (a..<a + R0).map { abs(buf[$0]) }.max()!; return (a..<a + R0).first { abs(buf[$0]) > m * 0.5 }! }
pos = loud.map { $0 - 48 }
var best = [Float](repeating: 0, count: sent.count)
for round in 0..<4 {
    tpl = [Float](repeating: 0, count: W); for p in pos { for k in 0..<W { tpl[k] += buf[p + k] } }
    let n = tpl.map { $0 * $0 }.reduce(0, +).squareRoot(); tpl = tpl.map { $0 / n }
    DispatchQueue.concurrentPerform(iterations: sent.count) { q in
        let a = Int(at(sent[q].1)); var b = (-1 as Float, 0)
        for i in stride(from: a, to: a + R0, by: 1) { let v = score(i); if v > b.0 { b = (v, i) } }
        lock.lock(); best[q] = b.0; pos[q] = b.1; lock.unlock()
    }
    _ = round
}
var res: [[Double]] = [[], []], missed = [0, 0]
for q in sent.indices { let k = sent[q].0; if best[q] < 0.6 { missed[k] += 1 } else { res[k].append((Double(pos[q]) - at(sent[q].1)) / r) } }
print("match with the average tick: median \(best.sorted()[best.count / 2])")
for (k, n) in ["USB", "Bluetooth"].enumerated() {
    let v = res[k].sorted(); if v.isEmpty { print("\(n): no onsets"); continue }
    let q = { (f: Double) in v[Int(f * Double(v.count - 1))] }, m = v.reduce(0, +) / Double(v.count), sd = (v.map { ($0 - m) * ($0 - m) }.reduce(0, +) / Double(v.count)).squareRoot()
    print(String(format: "%@: %d notes, %d missed; min %.1f median %.1f mean %.1f p90 %.1f p99 %.1f max %.1f sd %.1f ms", n, v.count, missed[k], v[0], q(0.5), m, q(0.9), q(0.99), v.last!, sd))
}
