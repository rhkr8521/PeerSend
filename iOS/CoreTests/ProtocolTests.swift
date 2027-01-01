import CryptoKit
import XCTest
@testable import PeerSendCore

typealias Stream = PeerSendCore.Stream
typealias Pipe = PeerSendCore.Pipe

let root = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()

func hex(_ value: String) -> Data {
    Data(stride(from: 0, to: value.count, by: 2).map { UInt8(value.dropFirst($0).prefix(2), radix: 16)! })
}

func hex(_ value: some Sequence<UInt8>) -> String { value.map { String(format: "%02x", $0) }.joined() }

/// 기기 둘 사이의 선. 보내는 것을 바꿔 볼 수 있다.
final class Memory: Stream, @unchecked Sendable {
    private let lock = NSLock()
    private var buffer = Data()
    private var closed = false
    private var count = 0
    private weak var other: Memory?
    var change: (Int, Data) -> Data = { $1 }

    static func pair() -> (Memory, Memory) {
        let (one, two) = (Memory(), Memory())
        (one.other, two.other) = (two, one)
        return (one, two)
    }

    func read(_ size: Int) async throws -> Data {
        while true {
            let (data, ended) = lock.withLock { () -> (Data?, Bool) in
                guard buffer.count >= size else { return (nil, closed) }
                defer { buffer = Data(buffer.dropFirst(size)) }
                return (Data(buffer.prefix(size)), false)
            }
            if let data { return data }
            if ended { throw Lost() }
            try await Task.sleep(nanoseconds: 1_000_000)
        }
    }

    func write(_ data: Data) async throws {
        let sent = change(count, data)
        count += 1
        other?.lock.withLock { other?.buffer.append(sent) }
    }

    func skip() async throws { _ = try await read(1) }
    func close() { other?.lock.withLock { other?.closed = true } }
}

final class ProtocolTests: XCTestCase {
    private func assertViolation(_ reason: String? = nil, line: UInt = #line, _ work: () async throws -> Void) async {
        do {
            try await work()
            XCTFail("accepted", line: line)
        } catch let violation as Violation {
            if let reason { XCTAssertEqual(violation.reason, reason, line: line) }
        } catch {
            XCTFail("\(error)", line: line)
        }
    }

    func testSameValuesAsTheComputer() async throws {
        let v = try parseJson(Data(contentsOf: root.appendingPathComponent("tests/vectors.json")))
        XCTAssertEqual(hex(Crypto.commitment(hex(v.text("sender_public")), hex(v.text("sender_nonce")))), v.text("commit"))
        let transcript = (v["messages"] as! [String]).reduce(Data()) { $0 + bigEndian($1.utf8.count) + Data($1.utf8) }
        for (mine, theirs) in [("sender_private", "receiver_public"), ("receiver_private", "sender_public")] {
            let key = try P256.KeyAgreement.PrivateKey(rawRepresentation: hex(v.text(mine)))
            let keys = try Crypto.derive(key, hex(v.text(theirs)), transcript)
            XCTAssertEqual([keys.sender.withUnsafeBytes { hex($0) }, keys.receiver.withUnsafeBytes { hex($0) }, keys.pin], ["sender_key", "receiver_key", "pin"].map(v.text))
        }
        let (one, two) = Memory.pair()
        let channel = SecureChannel(Pipe(one), send: SymmetricKey(data: hex(v.text("sender_key"))), receive: SymmetricKey(data: hex(v.text("receiver_key"))), pin: "")
        for record in v["sender_records"] as! [Message] {
            try await channel.send(.init(rawValue: UInt8(record.integer("type")!))!, hex(record.text("body")))
            let wire = try await two.read(record.text("wire").count / 2)
            XCTAssertEqual(hex(wire), record.text("wire"))
        }
        for name in v["filenames"] as! [[String]] { XCTAssertEqual(cleanFilename(name[0]), name[1]) }
    }

    func testBothSidesAgree() async throws {
        let (one, two) = Memory.pair()
        async let receiving = startReceiver(Pipe(two))
        let sender = try await startSender(Pipe(one))
        let receiver = try await receiving
        XCTAssertEqual(sender.pin, receiver.pin)
        try await sender.send(["t": "안녕"])
        let heard = try await receiver.receiveJson().text("t")
        XCTAssertEqual(heard, "안녕")
        try await receiver.send(.data, Data(count: Limits.plain - 1))
        let size = try await sender.receive().body.count
        XCTAssertEqual(size, Limits.plain - 1)
        two.change = { _, data in data.dropLast() + [data.last! &+ 1] }
        try await receiver.send(.data, Data([1]))
        await assertViolation { _ = try await sender.receive() }
    }

    func testNoticesSomeoneInTheMiddle() async throws {
        // 세 번째 메시지에서 공개키를 바꾸면 처음에 약속한 값과 달라진다
        let (one, two) = Memory.pair()
        one.change = { at, data in
            guard at == 1, var message = try? parseJson(data.dropFirst(4)) else { return data }
            message["key"] = P256.KeyAgreement.PrivateKey().publicKey.x963Representation.base64EncodedString()
            return bigEndian(encode(message).count) + encode(message)
        }
        async let sending = startSender(Pipe(one))
        await assertViolation("bad commitment") { _ = try await startReceiver(Pipe(two)) }
        _ = try? await sending
    }

    func testRefusesBadKeys() async {
        let good = P256.KeyAgreement.PrivateKey().publicKey.x963Representation
        for bad in [Data(count: 65), [2] + good.dropFirst(), good.dropLast() + [good.last! &+ 1], [4] + Data(repeating: 255, count: 64), good.dropLast(), Data([0])] {
            await assertViolation { _ = try Crypto.parsePublic(Data(bad)) }
        }
    }

    func testFilenamesStayInsideTheFolder() {
        for raw in ["../../etc/passwd", "..\\..\\x.exe", "/abs", "C:\\Windows\\a.txt", "..", ".", "", " ", "a/..", "\0", "a\0b", "nul", "COM1.txt", "con .txt", String(repeating: "x", count: 5000),
                    String(repeating: "가", count: 500) + ".jpg", "a:b", "file.txt:stream", "../\u{301}x", "a/\u{338}\u{301}", "a\r\n/b", "\u{301}"] {
            let name = cleanFilename(raw)
            XCTAssertFalse(name.isEmpty || name.unicodeScalars.contains { "/\\:\0".unicodeScalars.contains($0) } || name.hasPrefix(".") || name.utf8.count > 205, raw)
        }
        XCTAssertEqual(cleanFilename("사진_exe\u{202e}gpj."), "사진_exegpj")
        XCTAssertEqual(cleanFilename("con .txt"), "_con.txt")
        XCTAssertEqual(cleanLabel("  내\n휴대폰\u{200b} "), "내휴대폰")
    }

    func testRefusesBadOffers() async throws {
        func offer(_ files: String) throws -> Offer { try parseOffer(parseJson(Data(#"{"t":"offer","files":\#(files)}"#.utf8))) }
        func item(_ size: String) -> String { #"[{"name":"a","size":\#(size)}]"# }
        func many(_ n: Int, _ size: String) -> String { "[" + Array(repeating: #"{"name":"a","size":\#(size)}"#, count: n).joined(separator: ",") + "]" }
        for bad in ["null", "[]", #"["a"]"#, "[{}]", item("-1"), item("1.5"), item("true"), item(#""1""#), item("1152921504606846976"), item("99999999999999999999999"), item("1e30"),
                    many(2, "1125899906842624"), many(1001, "1")] {
            await assertViolation { _ = try offer(bad) }
        }
        for bad in [#"{"a":"# + String(repeating: "[", count: 400) + String(repeating: "]", count: 400) + "}", String(repeating: "[", count: 100_000), String(repeating: #"{"a":"#, count: 100_000), "", "1", "[]"] {
            await assertViolation { _ = try parseJson(Data(bad.utf8)) }
        }
        XCTAssertEqual(try parseJson(Data(#"{"a":"[[[[[[[[[[[[[[[[[[[[\\\"{{{{"}"#.utf8)).text("a").count, 26)
        XCTAssertEqual(try offer(item("1")).name, "?")
    }

    func testServerAddresses() {
        XCTAssertEqual(cleanServer(" https://A.example.com/path "), "a.example.com")
        XCTAssertEqual(cleanServer("wss://a.example.com:8443"), "a.example.com:8443")
        for bad in ["", "a.com:", "user@a.com", "a..com", "a.com:0", "a.com:99999", "-a.com", "a b.com", "한글.com", "a.com?x", "a.com\nb.com"] { XCTAssertNil(cleanServer(bad), bad) }
        XCTAssertEqual(knownSystem("<b>"), "")
    }
}
