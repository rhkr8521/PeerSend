import Network
import XCTest
@testable import PeerSendCore

/// 진짜 PC 엔진(tests/peer.py)과 주고받는다. PEERSEND_PYTHON이 없으면 건너뛴다.
@MainActor
final class EngineTests: XCTestCase {
    private struct FolderStore: Store {
        let folder: URL
        var space = Int64.max

        struct File: Part {
            let handle: FileHandle
            let path, target: URL
            func write(_ data: Data) throws { try handle.write(contentsOf: data) }
            func finish(sender: String) throws {
                try handle.close()
                try FileManager.default.moveItem(at: path, to: target)
            }

            func discard() {
                try? handle.close()
                try? FileManager.default.removeItem(at: path)
            }
        }

        func freeSpace() -> Int64 { space }
        func create(_ file: FileItem) throws -> Part {
            let path = folder.appendingPathComponent(UUID().uuidString)
            FileManager.default.createFile(atPath: path.path, contents: nil)
            return File(handle: try FileHandle(forWritingTo: path), path: path, target: folder.appendingPathComponent(file.name))
        }
    }

    private final class Box: @unchecked Sendable {
        private let lock = NSLock()
        private var rest = Data()
        private var events: [Message] = []
        func add(_ data: Data) {
            lock.withLock {
                rest += data
                while let end = rest.firstIndex(of: 10) {
                    if let event = try? parseJson(Data(rest[..<end])) { events.append(event) }
                    rest = Data(rest[(end + 1)...])
                }
            }
        }

        func take() -> Message? { lock.withLock { events.isEmpty ? nil : events.removeFirst() } }
    }

    private var processes: [Process] = []
    private var folders: [URL] = []
    private var results: [Finished] = []
    private var inbox: URL!
    private var phone: Engine!

    private func folder() -> URL {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("peersend-\(UUID().uuidString)/inbox")
        try! FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        folders.append(url.deletingLastPathComponent())
        return url
    }

    private func engine(_ store: FolderStore, answerLimit: Double = 20) -> Engine {
        let engine = Engine(store: store, os: "ios", name: { "내 휴대폰" }, answerLimit: answerLimit)
        engine.finished = { [unowned self] in results.append($0) }
        return engine
    }

    override func setUp() async throws {
        try XCTSkipIf(ProcessInfo.processInfo.environment["PEERSEND_PYTHON"] == nil)
        inbox = folder()
        phone = engine(FolderStore(folder: inbox))
    }

    override func tearDown() async throws {
        phone?.stopListening()
        processes.forEach { $0.terminate() }
        folders.forEach { try? FileManager.default.removeItem(at: $0) }
    }

    private func launch(_ path: String, _ arguments: [String], _ environment: [String: String]? = nil) throws -> (Process, FileHandle, FileHandle) {
        let process = Process(), input = Foundation.Pipe(), output = Foundation.Pipe()
        process.executableURL = URL(fileURLWithPath: path)
        process.arguments = arguments
        if let environment { process.environment = environment }
        (process.standardInput, process.standardOutput) = (input, output)
        if environment != nil { process.standardError = FileHandle.nullDevice }
        try process.run()
        processes.append(process)
        return (process, input.fileHandleForWriting, output.fileHandleForReading)
    }

    private func eventually<Value>(_ what: String, _ limit: Double = 20, line: UInt = #line, _ find: () -> Value?) async throws -> Value {
        let end = Date() + limit
        while Date() < end {
            if let value = find() { return value }
            try await Task.sleep(nanoseconds: 2_000_000)
        }
        XCTFail("no \(what)", line: line)
        throw Lost()
    }

    private final class Computer {
        let box = Box()
        let inbox: URL
        let input: FileHandle
        init(inbox: URL, input: FileHandle, output: FileHandle) {
            (self.inbox, self.input) = (inbox, input)
            output.readabilityHandler = { [box] in box.add($0.availableData) }
        }

        func tell(_ order: Message) { input.write(encode(order) + [10]) }
    }

    private func computer(_ options: String...) async throws -> (pc: Computer, peer: Peer) {
        let folder = folder()
        let (_, input, output) = try launch(ProcessInfo.processInfo.environment["PEERSEND_PYTHON"]!, [root.appendingPathComponent("tests/peer.py").path, folder.path] + options)
        let pc = Computer(inbox: folder, input: input, output: output)
        let port = try await next(pc, "ready").integer("port")!
        return (pc, Peer(id: "pc", name: "서재 PC", os: "windows", endpoint: .hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: UInt16(port))!)))
    }

    private func next(_ pc: Computer, _ name: String, line: UInt = #line) async throws -> Message {
        try await eventually("\(name) from the computer", line: line) {
            while let event = pc.box.take() { if event.text("event") == name { return event } }
            return nil
        }
    }

    private func result(line: UInt = #line) async throws -> Finished {
        try await eventually("result", line: line) { results.isEmpty ? nil : results.removeFirst() }
    }

    private func asked(line: UInt = #line) async throws -> Request { try await eventually("request", line: line) { phone.request } }

    private func file(_ name: String, _ size: Int) -> Outgoing {
        let url = folder().appendingPathComponent(name)
        var data = Data(count: size)
        data.withUnsafeMutableBytes { arc4random_buf($0.baseAddress, size) }
        if size == 0 { data = Data() }
        try! data.write(to: url)
        return Outgoing(id: name, name: name, size: Int64(size), url: url)
    }

    private func contents(_ folder: URL) -> [String: Data] {
        Dictionary(uniqueKeysWithValues: try! FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil).map {
            ($0.lastPathComponent.precomposedStringWithCanonicalMapping, try! Data(contentsOf: $0))
        })
    }

    private func expected(_ files: [Outgoing]) -> [String: Data] { Dictionary(uniqueKeysWithValues: files.map { ($0.name, try! Data(contentsOf: $0.url)) }) }

    func testSendsToTheComputer() async throws {
        let (pc, peer) = try await computer()
        let files = [file("큰 사진.jpg", 5_000_001), file("빈 파일", 0), file("a.txt", 10)]
        try phone.send(files, to: peer)
        let request = try await next(pc, "request")["value"] as! Message
        XCTAssertEqual([request.text("name"), request.text("os")], ["내 휴대폰", "ios"])
        let pin = try await eventually("waiting") { phone.transfer?.phase == .waiting ? phone.transfer?.pin : nil }
        XCTAssertEqual(pin, request.text("pin"))
        XCTAssertThrowsError(try phone.send(files, to: peer))
        pc.tell(["answer": true])
        let end = try await result()
        XCTAssertEqual(end, Finished(sending: true, peer: "시험 PC", error: "", count: 3))
        XCTAssertEqual(contents(pc.inbox), expected(files))
    }

    func testReceivesFromTheComputer() async throws {
        let (pc, _) = try await computer()
        let files = [file("회의록.docx", 3_000_000), file("빈 파일", 0)]
        let port = try await phone.listen(port: 0)
        pc.tell(["send": files.map(\.url.path), "port": Int(port)])
        let request = try await asked()
        XCTAssertEqual([request.name, request.files[0].name], ["시험 PC", "회의록.docx"])
        XCTAssertEqual(request.total, 3_000_000)
        let pin = try await next(pc, "pin").text("value")
        XCTAssertEqual(pin, request.pin)
        XCTAssertEqual(contents(inbox), [:]) // 누르기 전에는 아무것도 만들지 않는다
        phone.answer(request.id, true)
        let end = try await result(), theirs = try await next(pc, "finished")
        XCTAssertEqual(end, Finished(sending: false, peer: "시험 PC", error: "", count: 2))
        XCTAssertEqual(theirs.text("error"), "")
        XCTAssertEqual(contents(inbox), expected(files))
    }

    func testDeclines() async throws {
        let (pc, peer) = try await computer()
        try phone.send([file("a", 10)], to: peer)
        _ = try await next(pc, "request")
        pc.tell(["answer": false])
        let first = try await result()
        XCTAssertEqual(first.error, "declined")
        let port = try await phone.listen(port: 0)
        pc.tell(["send": [file("a", 10).url.path], "port": Int(port)])
        phone.answer(try await asked().id, false)
        let theirs = try await next(pc, "finished")
        XCTAssertEqual(theirs.text("error"), "declined")
        XCTAssertEqual(contents(inbox), [:])
    }

    func testAnswersWhenThereIsNoSpaceOrNobody() async throws {
        let (pc, _) = try await computer()
        phone = engine(FolderStore(folder: folder(), space: 1000))
        pc.tell(["send": [file("a", 10).url.path], "port": Int(try await phone.listen(port: 0))])
        phone.answer(try await asked().id, true)
        var theirs = try await next(pc, "finished")
        let mine = try await result()
        XCTAssertEqual([theirs.text("error"), mine.error], ["space", "space"])
        phone.stopListening()
        phone = engine(FolderStore(folder: folder()), answerLimit: 0.2)
        pc.tell(["send": [file("a", 10).url.path], "port": Int(try await phone.listen(port: 0))])
        theirs = try await next(pc, "finished")
        XCTAssertEqual(theirs.text("error"), "timeout")
    }

    func testStopsWhenEitherSideStops() async throws {
        let (pc, peer) = try await computer()
        let big = file("big", 300_000_000)
        let port = try await phone.listen(port: 0)
        for (sending, mine) in [(true, true), (true, false), (false, true), (false, false)] {
            if sending {
                try phone.send([big], to: peer)
                _ = try await next(pc, "request")
                pc.tell(["answer": true])
            } else {
                pc.tell(["send": [big.url.path], "port": Int(port)])
                phone.answer(try await asked().id, true)
            }
            _ = try await eventually("progress") { (phone.transfer?.done ?? 0) > 1_000_000 ? true : nil }
            if mine { phone.cancel() } else { pc.tell(["cancel": true]) }
            let here = try await result(), there = try await next(pc, "finished")
            XCTAssertEqual([here.error, there.text("error")], mine ? ["cancelled", "cancelled_by_peer"] : ["cancelled_by_peer", "cancelled"], "sending \(sending)")
        }
        XCTAssertEqual(contents(inbox).count + contents(pc.inbox).count, 0) // 받다 만 것은 지운다
    }

    func testConnectsThroughTheTunnel() async throws {
        let binary = try XCTUnwrap(ProcessInfo.processInfo.environment["PEERSEND_TUNNEL_BIN"])
        let server = "127.0.0.1:\(Int.random(in: 20000..<40000))"
        _ = try launch(binary, ["serve"], ["LISTEN": server, "TLS": "off", "ACCESS_KEY": "secret key", "RUNTIME_DIRECTORY": folder().path])
        let (pc, _) = try await computer(server, "secret key")
        let code = try await next(pc, "code").text("value")
        let photo = file("제주도.jpg", 8_000_000)
        for (tried, key, reason) in [(code == "000000" ? "111111" : "000000", "secret key", "not_found"), (code, "wrong key", "denied")] {
            try phone.send([photo], code: tried, server: server, key: key)
            let end = try await result()
            XCTAssertEqual(end.error, reason)
        }
        try phone.send([photo], code: code, server: server, key: "secret key")
        let request = try await next(pc, "request")["value"] as! Message
        XCTAssertEqual(request["remote"] as? Bool, true)
        pc.tell(["answer": true])
        var end = try await result()
        XCTAssertEqual(end, Finished(sending: true, peer: "시험 PC", error: "", count: 1))
        XCTAssertEqual(contents(pc.inbox), expected([photo]))

        var state = TunnelState()
        let listener = TunnelListener(server: server, key: "secret key", changed: { state = $0 }, incoming: phone.remote)
        listener.start()
        let mine = try await eventually("code") { state.code }
        listener.stop()
        listener.start()
        state = TunnelState()
        let again = try await eventually("code") { state.code }
        XCTAssertEqual(mine, again)
        pc.tell(["send": [photo.url.path], "code": again])
        let asked = try await asked()
        XCTAssertTrue(asked.remote)
        phone.answer(asked.id, true)
        end = try await result()
        XCTAssertEqual(end, Finished(sending: false, peer: "시험 PC", error: "", count: 1))
        XCTAssertEqual(contents(inbox), expected([photo]))
        listener.stop()
    }

    func testFailsClearly() async throws {
        let (pc, peer) = try await computer()
        try phone.send([file("a", 10)], to: Peer(id: "x", name: "x", os: "", endpoint: .hostPort(host: "127.0.0.1", port: 1)))
        var end = try await result()
        XCTAssertEqual(end.error, "connect")
        let shrunk = file("a", 1_000_000)
        try phone.send([Outgoing(id: "a", name: "a", size: 2_000_000, url: shrunk.url)], to: peer)
        _ = try await next(pc, "request")
        pc.tell(["answer": true])
        end = try await result()
        let theirs = try await next(pc, "finished")
        XCTAssertEqual([end.error, theirs.text("error")], ["file", "cancelled_by_peer"])
    }

    /// 답하기 전에 아무것도 안 하는 연결이 쌓이지 않는다.
    func testLimitsStrangers() async throws {
        let port = try await phone.listen(port: 0)
        var held: [NWConnection] = []
        for _ in 0..<12 {
            let connection = NWConnection(to: .hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: port)!), using: .tcp)
            try await connection.open(5)
            held.append(connection)
        }
        var closed = 0
        for connection in held { connection.receive(minimumIncompleteLength: 1, maximumLength: 1) { _, _, _, _ in Task { @MainActor in closed += 1 } } }
        _ = try await eventually("closing") { closed == 8 ? true : nil }
        held.forEach { $0.cancel() }
    }
}
