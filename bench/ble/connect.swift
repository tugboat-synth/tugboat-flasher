// SPDX-License-Identifier: MIT
// Finds a BLE-MIDI device by the start of its name, connects it and has macOS make its MIDI port; holds it for the given
// seconds. Usage: connect NAME SECONDS [scan]
import CoreBluetooth
import CoreMIDI
import Foundation

setvbuf(stdout, nil, _IOLBF, 0)
let want = CommandLine.arguments[1].lowercased(), hold = Double(CommandLine.arguments[2])!, scanOnly = CommandLine.arguments.count > 3
let midi = CBUUID(string: "03B80E5A-EDE8-4B33-A751-6CE34EC4C700")
let t0 = Date()
func say(_ s: String) { print(String(format: "%6.2f s  ", Date().timeIntervalSince(t0)) + s) }

final class Link: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate {
    var c: CBCentralManager!, dev: CBPeripheral?, seen = 0
    override init() { super.init(); c = CBCentralManager(delegate: self, queue: nil) }
    func centralManagerDidUpdateState(_ m: CBCentralManager) {
        say("Bluetooth state \(m.state.rawValue) (5 = on, 3 = not allowed)")
        if m.state == .poweredOn { m.scanForPeripherals(withServices: nil, options: [CBCentralManagerScanOptionAllowDuplicatesKey: true]) }
        if m.state == .unauthorized { exit(3) }
    }
    func centralManager(_ m: CBCentralManager, didDiscover p: CBPeripheral, advertisementData a: [String: Any], rssi: NSNumber) {
        let name = a[CBAdvertisementDataLocalNameKey] as? String ?? p.name ?? "?"
        guard name.lowercased().hasPrefix(want) || (a[CBAdvertisementDataServiceUUIDsKey] as? [CBUUID] ?? []).contains(midi) else { return }
        seen += 1
        if seen <= 5 || seen % 50 == 0 { say("seen \(seen): \(name), \(rssi) dBm") }
        guard !scanOnly, dev == nil, name.lowercased().hasPrefix(want) else { return }
        dev = p; p.delegate = self; m.stopScan(); say("connecting to \(name)"); m.connect(p)
    }
    func centralManager(_ m: CBCentralManager, didConnect p: CBPeripheral) { say("connected"); p.discoverServices([midi]) }
    func centralManager(_ m: CBCentralManager, didFailToConnect p: CBPeripheral, error: Error?) { say("did not connect: \(String(describing: error))"); exit(4) }
    func centralManager(_ m: CBCentralManager, didDisconnectPeripheral p: CBPeripheral, error: Error?) { say("LOST: \(String(describing: error))"); exit(5) }
    func peripheral(_ p: CBPeripheral, didDiscoverServices e: Error?) {
        say("MIDI service: \(p.services?.count ?? 0) \(e.map { "\($0)" } ?? "")")
        p.services?.forEach { p.discoverCharacteristics(nil, for: $0) }
    }
    func peripheral(_ p: CBPeripheral, didDiscoverCharacteristicsFor s: CBService, error e: Error?) {
        guard let ch = s.characteristics?.first else { say("no characteristic \(String(describing: e))"); return }
        say("characteristic \(ch.uuid), properties \(ch.properties.rawValue)")
        p.readValue(for: ch)                     // (BLE-MIDI: the first read may start the pairing)
        p.setNotifyValue(true, for: ch)
    }
    func peripheral(_ p: CBPeripheral, didUpdateNotificationStateFor c: CBCharacteristic, error e: Error?) {
        say("notifications \(c.isNotifying) \(e.map { "\($0)" } ?? "")")
        for d in [0.0, 3, 8] {
            DispatchQueue.main.asyncAfter(deadline: .now() + d) {
                say("macOS MIDI port asked for: \(MIDIBluetoothDriverActivateAllConnections()), devices: " + (0..<MIDIGetNumberOfDevices()).map { i in
                    var n: Unmanaged<CFString>?; MIDIObjectGetStringProperty(MIDIGetDevice(i), kMIDIPropertyName, &n)
                    return (n?.takeRetainedValue() as String?) ?? "?" }.joined(separator: ", "))
            }
        }
    }
}
let link = Link()
DispatchQueue.main.asyncAfter(deadline: .now() + hold) { say("end; advertisements seen: \(link.seen)"); if let d = link.dev { link.c.cancelPeripheralConnection(d) }; exit(link.seen > 0 ? 0 : 2) }
dispatchMain()
