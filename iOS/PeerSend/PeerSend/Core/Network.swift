import Foundation
import Network

private func serialQueue(_ name: String) -> DispatchQueue { DispatchQueue(label: "PeerSend.\(name)", autoreleaseFrequency: .workItem) }

private func tcpOptions() -> NWProtocolTCP.Options {
    let tcp = NWProtocolTCP.Options()
    tcp.noDelay = true
    tcp.enableKeepalive = true // 말없이 사라진 상대를 알아챈다
    tcp.keepaliveIdle = 30
    tcp.keepaliveInterval = 10
    tcp.keepaliveCount = 3
    return tcp
}

/// 같은 네트워크의 기기와 주고받을 때 쓴다.
func nearbyParameters() -> NWParameters {
    let parameters = NWParameters(tls: nil, tcp: tcpOptions())
    parameters.prohibitedInterfaceTypes = [.cellular]
    return parameters
}

extension NWConnection {
    /// 연결될 때까지 기다린다.
    func open(_ limit: Double) async throws {
        let opened = Deferred<Void>()
        stateUpdateHandler = { state in
            switch state {
            case .ready: opened.complete(.success(()))
            case .failed, .cancelled, .waiting(.posix(.ECONNREFUSED)): opened.complete(.failure(Lost()))
            default: break
            }
        }
        start(queue: serialQueue("connection"))
        do {
            try await within(limit) { try await opened.value() }
        } catch {
            cancel()
            throw error
        }
    }

    fileprivate func push(_ data: Data, _ context: ContentContext = .defaultMessage) async throws {
        try await withCheckedThrowingContinuation { (done: CheckedContinuation<Void, Error>) in
            send(content: data, contentContext: context, completion: .contentProcessed { $0 == nil ? done.resume() : done.resume(throwing: Lost()) })
        }
    }
}

final class NetworkStream: Stream {
    private let connection: NWConnection
    init(_ connection: NWConnection) { self.connection = connection }

    private func some(_ limit: Int) async throws -> Data {
        try await withCheckedThrowingContinuation { done in
            connection.receive(minimumIncompleteLength: 1, maximumLength: limit) { data, _, _, _ in
                if let data, !data.isEmpty { done.resume(returning: data) } else { done.resume(throwing: Lost()) }
            }
        }
    }

    func read(_ size: Int) async throws -> Data {
        var result = Data(capacity: size)
        while result.count < size { result.append(try await some(size - result.count)) }
        return result
    }

    func write(_ data: Data) async throws { try await connection.push(data) }
    func skip() async throws { _ = try await some(64 * 1024) }
    func close() { connection.cancel() }
}

// ===== 터널 서버 (docs/protocol.md 5번) =====

let publicServer = "tunnel.peersend.rhkr8521.com"

/// tunnel.example.com 또는 tunnel.example.com:8443. 쓸 수 없으면 nil
func cleanServer(_ value: String) -> String? {
    var host = value.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    if let scheme = host.range(of: "^[a-z]+://", options: .regularExpression) { host.removeSubrange(scheme) }
    host = String(host.prefix { $0 != "/" })
    let label = "[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
    guard host.range(of: "^\(label)(\\.\(label))*(:[0-9]{1,5})?$", options: .regularExpression) != nil, !host.contains("\n") else { return nil }
    let parts = host.split(separator: ":")
    guard parts[0].count <= 253, (1...65535).contains(parts.count > 1 ? Int(parts[1]) ?? 0 : 443) else { return nil }
    return host
}

/// 서버가 보내는 글은 지시이고, 그 밖은 상대 기기와 오가는 바이트다.
private final class TunnelSocket: Stream, @unchecked Sendable {
    private let connection: NWConnection
    private var buffer = Data()

    init(_ server: String) throws {
        let host = server.prefix { $0 != ":" }
        // 암호화하지 않은 연결은 이 기기 안에서 시험할 때만 쓴다
        let local = host == "localhost" || host == "127.0.0.1"
        guard let url = URL(string: "\(local ? "ws" : "wss")://\(server)/v2") else { throw Failure("connect") }
        let parameters = NWParameters(tls: local ? nil : .init(), tcp: tcpOptions())
        let web = NWProtocolWebSocket.Options()
        web.autoReplyPing = true
        web.maximumMessageSize = Limits.plain + 64
        parameters.defaultProtocolStack.applicationProtocols.insert(web, at: 0)
        connection = NWConnection(to: .url(url), using: parameters)
    }

    private func message() async throws -> (text: Bool, body: Data) {
        try await withCheckedThrowingContinuation { done in
            connection.receiveMessage { data, context, _, error in
                let kind = (context?.protocolMetadata(definition: NWProtocolWebSocket.definition) as? NWProtocolWebSocket.Metadata)?.opcode
                if error == nil, kind == .text || kind == .binary {
                    done.resume(returning: (kind == .text, data ?? Data()))
                } else {
                    done.resume(throwing: Lost())
                }
            }
        }
    }

    private func push(_ data: Data, _ kind: NWProtocolWebSocket.Opcode) async throws {
        try await connection.push(data, NWConnection.ContentContext(identifier: "message", metadata: [NWProtocolWebSocket.Metadata(opcode: kind)]))
    }

    /// 첫마디를 보내고 바라던 답을 받는다.
    func start(_ hello: Message, _ expected: String) async throws -> Message {
        do {
            try await connection.open(15)
            try await push(encode(hello), .text)
            let reply = try await within(25) { [self] in try await order() }
            guard reply.text("t") == expected else { throw Failure(reply.text("error").isEmpty ? "connect" : reply.text("error")) }
            return reply
        } catch {
            close()
            if error is Lost || error is Violation { throw Failure("connect") }
            throw error
        }
    }

    func order() async throws -> Message {
        while true {
            let (text, body) = try await message()
            if text { return try parseJson(body) }
        }
    }

    private func fill() async throws {
        while buffer.isEmpty {
            let (text, body) = try await message()
            if !text { buffer = body }
        }
    }

    func read(_ size: Int) async throws -> Data {
        var result = Data(capacity: size)
        while result.count < size {
            try await fill()
            let part = buffer.prefix(size - result.count)
            result.append(part)
            buffer = buffer.dropFirst(part.count)
        }
        return result
    }

    func skip() async throws {
        buffer = Data()
        try await fill()
    }

    func write(_ data: Data) async throws {
        var rest = data[...]
        while !rest.isEmpty {
            try await push(Data(rest.prefix(Limits.plain)), .binary)
            rest = rest.dropFirst(Limits.plain)
        }
    }

    func close() { connection.cancel() }
}

func connectTunnel(server: String, key: String, code: String) async throws -> Stream {
    let socket = try TunnelSocket(server)
    _ = try await socket.start(["t": "connect", "key": key, "code": code], "joined")
    return socket
}

struct TunnelState: Equatable {
    var code: String?
    var error = ""
}

/// 서버에 연결해 두고 내 코드로 들어오는 요청을 받는다.
@MainActor
final class TunnelListener {
    private let server: String
    private let key: String
    private let changed: (TunnelState) -> Void
    private let incoming: (Stream) async -> Void
    private var resume = ""
    private var job: Task<Void, Never>?
    private var pause: Task<Void, Never>?
    private var joins = 0

    init(server: String, key: String, changed: @escaping (TunnelState) -> Void, incoming: @escaping (Stream) async -> Void) {
        (self.server, self.key, self.changed, self.incoming) = (server, key, changed, incoming)
    }

    func start() {
        if job == nil { job = Task { await run() } }
    }

    /// 다시 start()하면 2분 안에는 같은 코드를 쓴다.
    func stop() {
        job?.cancel()
        pause?.cancel()
        job = nil
    }

    /// 다음 시도를 기다리는 중이면 바로 한다.
    func retry() { pause?.cancel() }

    private func run() async {
        var wait = 1.0
        while !Task.isCancelled {
            var error = "connect"
            do {
                let socket = try TunnelSocket(server)
                defer { socket.close() }
                let ready = try await socket.start(["t": "listen", "key": key, "resume": resume], "ready")
                let code = ready.text("code")
                guard code.range(of: "^[0-9]{6}$", options: .regularExpression) != nil else { throw Failure("connect") }
                resume = ready.text("resume")
                wait = 1
                if Task.isCancelled { return }
                changed(TunnelState(code: code))
                while true {
                    let order = try await Deferred { try await socket.order() }.value()
                    if order.text("t") == "incoming" { join(order.text("id")) }
                }
            } catch let failure as Failure {
                error = failure.reason
            } catch {}
            if Task.isCancelled { return }
            changed(TunnelState(error: wait > 1 || error != "connect" ? error : ""))
            // 키가 틀리면 자주 다시 해도 소용없고, 서버가 이 주소를 막을 수 있다
            let seconds = (error == "denied" ? 300 : wait) * .random(in: 0.8...1.2)
            let pause = Task<Void, Never> { try? await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000)) }
            self.pause = pause
            await pause.value
            wait = min(wait * 2, 60)
        }
    }

    private func join(_ id: String) {
        guard joins < 8 else { return }
        joins += 1
        Task { // 전송 중에 서버 연결이 끊겨도 이미 시작한 전송은 계속한다
            let socket = try? TunnelSocket(server)
            let joined = (try? await socket?.start(["t": "join", "id": id], "joined")) != nil
            joins -= 1
            if let socket, joined { await incoming(socket) }
        }
    }
}
