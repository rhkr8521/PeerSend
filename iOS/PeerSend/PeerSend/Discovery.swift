import Foundation
import Network

/// 같은 네트워크의 기기 찾기 (DNS-SD). 이 기기를 알리는 일은 Engine.listen이 한다.
@MainActor
final class Discovery {
    private static let type = "_peersend._tcp"
    private let id = Crypto.random(8).map { String(format: "%02x", $0) }.joined()
    private let changed: (_ peers: [Peer], _ blocked: Bool) -> Void
    private var browser: NWBrowser?
    private var peers: [Peer] = []
    private var unreachable: Set<String> = []
    private var blocked = false

    init(changed: @escaping ([Peer], Bool) -> Void) { self.changed = changed }

    func service(name: String, os: String) -> NWListener.Service {
        NWListener.Service(name: id, type: Self.type, txtRecord: NWTXTRecord(["v": "2", "id": id, "n": name, "os": os]))
    }

    func start() {
        stop()
        let browser = NWBrowser(for: .bonjourWithTXTRecord(type: Self.type, domain: nil), using: nearbyParameters())
        browser.browseResultsChangedHandler = { [weak self] results, _ in
            MainActor.assumeIsolated { self?.show(results) }
        }
        browser.stateUpdateHandler = { [weak self] state in
            MainActor.assumeIsolated {
                // 사용자가 로컬 네트워크 접근을 허용하지 않았다
                if case .waiting(.dns(-65570)) = state { self?.blocked = true } else if case .ready = state { self?.blocked = false } else { return }
                self?.publish()
            }
        }
        browser.start(queue: .main)
        self.browser = browser
    }

    func stop() {
        browser?.browseResultsChangedHandler = nil
        browser?.stateUpdateHandler = nil
        browser?.cancel()
        browser = nil
        peers = []
        unreachable = []
        publish()
    }

    /// 연결되지 않은 기기를 다시 알릴 때까지 목록에서 뺀다.
    func forget(_ peer: String) {
        unreachable.insert(peer)
        publish()
    }

    private func show(_ results: Set<NWBrowser.Result>) {
        var found: [String: Peer] = [:]
        for result in results.prefix(100) {
            guard case .service(let service, _, _, _) = result.endpoint, service != id, case .bonjour(let record) = result.metadata, record["v"] == "2" else { continue }
            let name = cleanLabel(record["n"] ?? "")
            found[service] = Peer(id: service, name: name.isEmpty ? "?" : name, os: knownSystem(record["os"] ?? ""), endpoint: result.endpoint)
        }
        unreachable.formIntersection(found.keys)
        peers = found.values.sorted { ($0.name.lowercased(), $0.id) < ($1.name.lowercased(), $1.id) }
        publish()
    }

    private func publish() { changed(peers.filter { !unreachable.contains($0.id) }, blocked) }
}
