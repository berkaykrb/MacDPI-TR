import Foundation
import Darwin

struct BackendStatus: Decodable {
    var schema: Int?
    var state: String?
    var pid: Int32?
    var updated_at: Double?
    var profile: String?
    var service: String?
    var message: String?
    var needs_recovery: Bool?
    var requires_sync: Bool?
    var legacy: Bool?
    var auto_reconnect: Bool?
    var capabilities: [String]?
    var retry_attempt: Int?
    var retry_at: Double?

    var phase: String { state ?? (pid == nil ? "stopped" : "connected") }

    func validated(now: Double, isAlive: (Int32) -> Bool) -> BackendStatus {
        let active = ["starting", "connected", "reconnecting", "stopping", "repairing"].contains(phase)
        guard active else { return self }
        let alive = pid.map(isAlive) ?? false
        let fresh = schema != 2 || now - (updated_at ?? 0) <= 8
        if !alive || !fresh {
            return BackendStatus(state: "recoveryRequired", message: "Arka plan süreci yanıt vermiyor. Ağ ayarlarını onar.", needs_recovery: true)
        }
        return self
    }
}

enum ConnectionPhase: String {
    case idle, authorizing, starting, connected, reconnecting, stopping, repairing, unknown, failed, recoveryRequired
}

struct ConnectionModel {
    private(set) var phase: ConnectionPhase = .idle
    private(set) var backend = BackendStatus(state: "stopped")
    private(set) var message = ""
    private(set) var pendingAction: String?
    private var failureMessage: String?
    var isBusy: Bool { [.authorizing, .starting, .reconnecting, .stopping, .repairing].contains(phase) }
    var canStart: Bool { pendingAction == nil && (phase == .idle || (phase == .failed && backend.needs_recovery != true)) }
    var canStop: Bool { pendingAction == nil && [.starting, .connected, .reconnecting].contains(phase) }
    var canRepair: Bool { pendingAction == nil && ![.starting, .connected, .reconnecting, .stopping, .repairing].contains(phase) }

    mutating func begin(_ action: String, authorized: Bool) {
        pendingAction = action
        failureMessage = nil
        message = ""
        if authorized { phase = .authorizing }
        else if action == "stop" { phase = .stopping }
        else if action == "recover" { phase = .repairing }
        else { phase = .starting }
    }

    mutating func receive(_ snapshot: BackendStatus) {
        backend = snapshot
        // A stale stopped snapshot must not re-enable Start while the macOS
        // authorization sheet or the privileged launcher is still pending.
        guard pendingAction == nil else { return }
        message = failureMessage ?? snapshot.message ?? ""
        switch snapshot.phase {
        case "starting": phase = .starting
        case "connected": phase = .connected
        case "reconnecting": phase = .reconnecting
        case "stopping": phase = .stopping
        case "repairing": phase = .repairing
        case "unknown": phase = .unknown
        case "error": phase = snapshot.needs_recovery == true ? .recoveryRequired : .failed
        case "recoveryRequired": phase = .recoveryRequired
        default: phase = failureMessage == nil ? .idle : .failed
        }
    }

    mutating func finish(_ snapshot: BackendStatus, error: String? = nil) {
        pendingAction = nil
        receive(snapshot)
        if let error = error {
            failureMessage = error
            message = error
            if phase == .idle { phase = .failed }
        }
    }
}

enum StatusReader {
    static let directory = URL(fileURLWithPath: "/var/db/macdpi-tr", isDirectory: true)

    static func read(directory: URL = directory) -> BackendStatus {
        let file = directory.appendingPathComponent("status.json")
        do {
            let data = try Data(contentsOf: file)
            let value = try JSONDecoder().decode(BackendStatus.self, from: data)
            return value.validated(now: Date().timeIntervalSince1970) { pid in
                if kill(pid, 0) == 0 { return true }
                return errno == EPERM
            }
        } catch let error as NSError {
            if error.domain == NSCocoaErrorDomain && [NSFileReadNoPermissionError, NSFileReadUnknownError].contains(error.code) {
                return BackendStatus(state: "unknown", message: "Önceki sürümün bağlantısını görüntülemek için Durumu eşitle düğmesine bas.", requires_sync: true)
            }
            if error.domain == NSCocoaErrorDomain && error.code == NSFileReadNoSuchFileError {
                if FileManager.default.fileExists(atPath: directory.appendingPathComponent("backup.json").path) {
                    return BackendStatus(state: "recoveryRequired", message: "Önceki oturumun ağ ayarları kontrol edilmeli.", needs_recovery: true)
                }
                return BackendStatus(state: "stopped")
            }
            return BackendStatus(state: "unknown", message: "Bağlantı durumu okunamadı. Durumu eşitle düğmesini kullan.", requires_sync: true)
        }
    }
}
