import Foundation
import Network

// 파일을 주고받는 일. 화면과 iOS를 모르므로 Mac에서도 그대로 시험할 수 있다.

private let helloLimit = 15.0
private let stallLimit = 90.0
private let maxStrangers = 16 // 아직 무엇을 보낼지 말하지 않은 연결
private let maxStrangersPerAddress = 4

struct Peer: Identifiable, Equatable, Sendable {
    let id: String
    let name: String
    let os: String
    let endpoint: NWEndpoint
}

/// 보낼 파일
struct Outgoing: Identifiable, Equatable, Sendable {
    let id: String
    let name: String
    let size: Int64
    var media = false
    let url: URL

    /// 다른 앱이나 iCloud에 있는 파일은 읽는 동안만 권한을 얻는다.
    func read<Value>(_ work: (FileHandle) async throws -> Value) async throws -> Value {
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        guard let file = try? FileHandle(forReadingFrom: url) else { throw Failure("file") }
        defer { try? file.close() }
        return try await work(file)
    }
}

struct Request: Identifiable, Equatable, Sendable {
    let id: String
    let name: String
    let os: String
    let remote: Bool
    let pin: String
    let files: [FileItem]
    let total: Int64
}

struct Transfer: Equatable, Sendable {
    enum Phase { case connecting, waiting, moving, saving }

    let sending: Bool
    var peer: String
    var os: String
    var phase: Phase
    let count: Int
    let total: Int64
    var pin = ""
    var index = 0
    var file = ""
    var done: Int64 = 0
    var speed: Int64 = 0
    var remaining: Int64?
}

/// error가 비어 있으면 성공
struct Finished: Equatable, Sendable {
    let sending: Bool
    let peer: String
    let error: String
    let count: Int
}

/// 받는 중인 파일 하나. finish() 전에는 보이지 않는다.
protocol Part: Sendable {
    func write(_ data: Data) throws
    func finish(sender: String) throws
    func discard()
}

protocol Store: Sendable {
    func freeSpace() -> Int64
    func create(_ file: FileItem) throws -> Part
}

@MainActor
final class Engine {
    private(set) var request: Request? { didSet { changed() } }
    private(set) var transfer: Transfer? { didSet { changed() } }
    var changed: () -> Void = {}
    var finished: (Finished) -> Void = { _ in }

    private let store: Store
    private let os: String
    private let name: () -> String
    private let answerLimit: Double
    private let spareDisk: Int64
    private var busy = false
    private var stopWork: () -> Void = {}
    private var answered: Deferred<String>?
    private var strangers: [String: Int] = [:]
    private var listener: NWListener?

    init(store: Store, os: String, name: @escaping () -> String, answerLimit: Double = 120, spareDisk: Int64 = 200 * 1024 * 1024) {
        (self.store, self.os, self.name, self.answerLimit, self.spareDisk) = (store, os, name, answerLimit, spareDisk)
    }

    // ===== 켜고 끄기 =====

    /// 같은 네트워크에서 받기 시작한다. 연 포트를 돌려준다.
    @discardableResult
    func listen(port: UInt16 = 37021, service: NWListener.Service? = nil) async throws -> UInt16 {
        for port in Set([port, 0]).sorted(by: >) { // 쓰는 중이면 아무 포트나 연다
            let parameters = nearbyParameters()
            parameters.allowLocalEndpointReuse = true
            guard let listener = try? NWListener(using: parameters, on: NWEndpoint.Port(rawValue: port) ?? .any) else { continue }
            listener.service = service
            listener.newConnectionHandler = { [weak self] connection in
                Task { await self?.accept(connection) }
            }
            let ready = Deferred<Void>()
            listener.stateUpdateHandler = { state in
                switch state {
                case .ready: ready.complete(.success(()))
                case .failed, .cancelled: ready.complete(.failure(Lost()))
                default: break
                }
            }
            listener.start(queue: DispatchQueue(label: "PeerSend.listener"))
            if (try? await within(5) { try await ready.value() }) != nil, let opened = listener.port?.rawValue {
                stopListening()
                self.listener = listener
                return opened
            }
            listener.cancel()
        }
        throw Lost()
    }

    func stopListening() {
        listener?.cancel()
        listener = nil
    }

    private func accept(_ connection: NWConnection) async {
        var address = "?"
        if case .hostPort(let host, _) = connection.endpoint { address = String("\(host)".prefix { $0 != "%" }) }
        guard strangers.values.reduce(0, +) < maxStrangers, strangers[address, default: 0] < maxStrangersPerAddress, (try? await connection.open(5)) != nil else {
            return connection.cancel()
        }
        await receive(NetworkStream(connection), address, remote: false)
    }

    func remote(_ stream: Stream) async { await receive(stream, "tunnel", remote: true) }
    func cancel() { stopWork() }

    func answer(_ id: String, _ accept: Bool) {
        if request?.id == id { answered?.complete(.success(accept ? "" : "declined")) }
    }

    private func finish(_ result: Finished?) {
        stopWork = {}
        transfer = nil
        busy = false
        if let result { finished(result) }
    }

    private func change(_ edit: (inout Transfer) -> Void) {
        guard var next = transfer else { return }
        edit(&next)
        transfer = next
    }

    private func show(_ meter: Meter, _ total: Int64) {
        change {
            $0.done = meter.done
            $0.speed = meter.speed
            $0.remaining = meter.speed > 0 ? (total - meter.done) / meter.speed : nil
        }
    }

    /// 최근 4초의 속도
    private struct Meter {
        private(set) var done: Int64 = 0
        private(set) var speed: Int64 = 0
        private var marks = [(time: DispatchTime.now().uptimeNanoseconds, done: Int64(0))]

        /// 화면에 알릴 때가 됐으면 true
        mutating func add(_ size: Int, _ total: Int64) -> Bool {
            done += Int64(size)
            let now = DispatchTime.now().uptimeNanoseconds
            guard now - marks[marks.count - 1].time >= 200_000_000 || done >= total else { return false }
            marks.append((now, done))
            while marks.count > 2, now - marks[0].time > 4_000_000_000 { marks.removeFirst() }
            speed = Int64(Double(done - marks[0].done) * 1e9 / Double(max(1, now - marks[0].time)))
            return true
        }
    }

    /// 취소를 알린다. 이미 멈춘 일의 끝에서 부르므로 따로 한다.
    private nonisolated static func tellCancelled(_ channel: SecureChannel) async {
        await Task.detached {
            try? await within(2) {
                try await channel.send(["t": "cancel"])
                // 읽지 않은 것이 남은 채로 닫으면 연결이 강제로 끊기며 방금 보낸 취소도 사라진다
                try await channel.drain()
            }
        }.value
    }

    // ===== 보내기 =====

    func send(_ files: [Outgoing], to peer: Peer) throws {
        try start(files, peer.name, peer.os) {
            let connection = NWConnection(to: peer.endpoint, using: nearbyParameters())
            do {
                try await connection.open(8)
            } catch is Lost {
                throw Failure("connect")
            }
            return NetworkStream(connection)
        }
    }

    func send(_ files: [Outgoing], code: String, server: String, key: String) throws {
        try start(files, "\(code.prefix(3)) \(code.dropFirst(3))", "") {
            do {
                return try await connectTunnel(server: server, key: key, code: code)
            } catch let failure as Failure {
                throw ["not_found", "busy", "too_many", "denied", "full"].contains(failure.reason) ? failure : Failure("connect")
            }
        }
    }

    private func start(_ files: [Outgoing], _ peer: String, _ os: String, _ connect: @escaping @Sendable () async throws -> Stream) throws {
        guard (1...Limits.files).contains(files.count) else { throw Failure("files") }
        guard !busy else { throw Failure("busy") }
        busy = true
        transfer = Transfer(sending: true, peer: peer, os: os, phase: .connecting, count: files.count, total: files.reduce(0) { $0 + $1.size })
        let offer = encode(["t": "offer", "name": name(), "os": self.os, "files": files.map { ["name": $0.name, "size": $0.size] as Message }])
        let task = Task {
            let error = await send(files, offer, connect)
            finish(Finished(sending: true, peer: transfer?.peer ?? peer, error: error, count: files.count))
        }
        stopWork = { task.cancel() }
    }

    private nonisolated func send(_ files: [Outgoing], _ offer: Data, _ connect: @escaping @Sendable () async throws -> Stream) async -> String {
        var pipe: Pipe?
        var channel: SecureChannel?
        var reply: Deferred<String>? // 보내는 동안 상대가 멈추는지 본다
        var error = ""
        do {
            let opening = Deferred(connect)
            let line: Pipe
            do {
                line = Pipe(try await opening.value())
            } catch {
                Task.detached { try? await opening.value().close() } // 그만둔 뒤에 연결되면 닫는다
                throw error
            }
            pipe = line
            let secure = try await within(helloLimit) {
                let secure = try await startSender(line)
                try await secure.send(.json, offer)
                return secure
            }
            channel = secure
            await change {
                $0.pin = secure.pin
                $0.phase = .waiting
            }
            let first = try await within(answerLimit + 15) { Answer(try await secure.receiveJson()) }
            guard first.kind == "accept" else { throw Failure(first.kind == "decline" ? first.reason : "cancelled_by_peer") }
            await change { // 코드로 연결하면 상대가 수락한 뒤에야 이름을 안다
                $0.phase = .moving
                if !first.name.isEmpty { $0.peer = first.name }
                if !first.os.isEmpty { $0.os = first.os }
            }
            let stopped = Deferred { try await secure.receiveJson().text("t") }
            reply = stopped
            var meter = Meter()
            let total = files.reduce(0) { $0 + $1.size }
            for (at, file) in files.enumerated() {
                await change {
                    $0.index = at + 1
                    $0.file = file.name
                }
                guard file.size > 0 else { continue }
                try await file.read { handle in
                    var left = file.size
                    while left > 0 {
                        if stopped.isDone {
                            _ = try await stopped.value() // 끊겼으면 여기서 오류가 난다
                            throw Failure("cancelled_by_peer")
                        }
                        let size = Int(min(Int64(Limits.chunk), left))
                        guard let chunk = autoreleasepool(invoking: { try? handle.read(upToCount: size) }), !chunk.isEmpty else {
                            throw Failure("file") // 고른 뒤에 파일이 줄었거나 사라졌다
                        }
                        try await within(stallLimit) { try await secure.send(.data, chunk) }
                        left -= Int64(chunk.count)
                        if meter.add(chunk.count, total) { await show(meter, total) }
                    }
                }
            }
            try await secure.send(["t": "end"])
            await change { $0.phase = .saving }
            guard try await within(stallLimit, { try await stopped.value() }) == "saved" else { throw Failure("cancelled_by_peer") }
        } catch is CancellationError {
            error = "cancelled"
        } catch let failure as Failure {
            error = failure.reason
        } catch is Violation {
            error = channel == nil ? "version" : "lost"
        } catch _ {
            error = channel == nil ? "connect" : "lost"
            // 상대가 멈추고 끊은 것이면 그렇게 알린다
            if let reply, (try? await within(1) { try await reply.value() }) == "cancel" { error = "cancelled_by_peer" }
        }
        if let channel, error == "cancelled" || error == "file" { await Self.tellCancelled(channel) }
        pipe?.close()
        return error
    }

    private struct Answer: Sendable {
        let kind, reason, name, os: String
        init(_ message: Message) {
            kind = message.text("t")
            reason = declineReason(message)
            name = cleanLabel(message.text("name"))
            os = knownSystem(message.text("os"))
        }
    }

    // ===== 받기 =====

    private func receive(_ stream: Stream, _ address: String, remote: Bool) async {
        let pipe = Pipe(stream)
        defer { pipe.close() }
        guard strangers.values.reduce(0, +) < maxStrangers, strangers[address, default: 0] < maxStrangersPerAddress else { return }
        strangers[address, default: 0] += 1
        let met = try? await within(helloLimit) {
            let channel = try await startReceiver(pipe)
            return (channel, try parseOffer(try await channel.receiveJson()))
        }
        strangers[address, default: 1] -= 1
        if strangers[address] == 0 { strangers[address] = nil }
        if let (channel, offer) = met { await consider(channel, offer, remote) }
    }

    private func consider(_ channel: SecureChannel, _ offer: Offer, _ remote: Bool) async {
        func decline(_ reason: String) async {
            try? await within(5) { try await channel.send(["t": "decline", "reason": reason]) }
        }
        guard !busy else { return await decline("busy") }
        busy = true
        let decision = Deferred<String>()
        answered = decision
        // 답하기 전에 무엇이든 오면 취소했거나 규칙을 어긴 것이다. 내용은 보지 않고 끊는다
        let early = Deferred { try await channel.receive() }
        Task.detached {
            _ = try? await early.value()
            decision.complete(.success("gone"))
        }
        let timer = Task.detached { [answerLimit] in
            try await Task.sleep(nanoseconds: UInt64(answerLimit * 1_000_000_000))
            decision.complete(.success("timeout"))
        }
        request = Request(id: UUID().uuidString, name: offer.name, os: offer.os, remote: remote, pin: channel.pin, files: offer.files, total: offer.total)
        let reason = (try? await decision.value()) ?? "gone"
        timer.cancel()
        request = nil
        answered = nil
        let (sum, overflow) = offer.total.addingReportingOverflow(spareDisk)
        if reason == "gone" {
            finish(Finished(sending: false, peer: offer.name, error: "cancelled_by_peer", count: 0))
        } else if !reason.isEmpty {
            await decline(reason)
            finish(nil)
        } else if overflow || store.freeSpace() < sum {
            await decline("space")
            finish(Finished(sending: false, peer: offer.name, error: "space", count: 0))
        } else {
            transfer = Transfer(sending: false, peer: offer.name, os: offer.os, phase: .moving, count: offer.files.count, total: offer.total, pin: channel.pin)
            let accept = encode(["t": "accept", "name": name(), "os": os])
            let work = Task { await save(channel, offer, early, accept) }
            stopWork = { work.cancel() }
            finish(await work.value)
        }
    }

    private nonisolated func save(_ channel: SecureChannel, _ offer: Offer, _ first: Deferred<(kind: SecureChannel.Kind, body: Data)>, _ accept: Data) async -> Finished {
        var pending: Deferred<(kind: SecureChannel.Kind, body: Data)>? = first
        var part: Part?
        var saved = 0
        var error = ""

        func next() async throws -> Data? { // 끝이면 nil
            let record = pending ?? Deferred { try await channel.receive() }
            pending = nil
            let (kind, body) = try await within(stallLimit) { try await record.value() }
            if kind == .data { return body }
            let message = try parseJson(body).text("t")
            if message == "cancel" { throw Failure("cancelled_by_peer") }
            guard message == "end" else { throw Violation("unexpected message") }
            return nil
        }
        func disk<Value>(_ work: () throws -> Value) throws -> Value {
            do { return try autoreleasepool(invoking: work) } catch { throw Failure("disk") }
        }

        do {
            try await channel.send(.json, accept)
            var meter = Meter()
            for (at, file) in offer.files.enumerated() {
                await change {
                    $0.index = at + 1
                    $0.file = file.name
                }
                let writing = try disk { try store.create(file) }
                part = writing
                var left = file.size
                while left > 0 {
                    guard let body = try await next(), !body.isEmpty, body.count <= left else { throw Violation("more or less data than promised") }
                    try disk { try writing.write(body) }
                    left -= Int64(body.count)
                    if meter.add(body.count, offer.total) { await show(meter, offer.total) }
                }
                try disk { try writing.finish(sender: offer.name) }
                part = nil
                saved += 1
            }
            guard try await next() == nil else { throw Violation("more data than promised") }
            try await channel.send(["t": "saved"])
        } catch is CancellationError {
            error = "cancelled"
        } catch let failure as Failure {
            error = failure.reason
        } catch { // 끊겼거나 규칙을 어겼다. 아래에서 lost가 된다
        }
        if error.isEmpty, saved < offer.files.count { error = "lost" }
        part?.discard()
        if error == "cancelled" || error == "disk" { await Self.tellCancelled(channel) }
        return Finished(sending: false, peer: offer.name, error: saved < offer.files.count ? error : "", count: saved)
    }
}
