import CryptoKit
import Foundation

// PeerSend 통신 방식 v2 (docs/protocol.md). 상대가 보낸 값은 모두 믿지 않는다.

enum Limits {
    static let version = 2
    static let hello = 4096
    static let plain = 1024 * 1024
    static let chunk = 256 * 1024
    static let files = 1000
    static let size: Int64 = 1 << 50
}

/// 연결이 끊겼거나 제때 답이 없다.
struct Lost: Error {}

/// 상대가 규칙을 어겼다. 연결을 끊는다.
struct Violation: Error {
    let reason: String
    init(_ reason: String) { self.reason = reason }
}

/// 사용자에게 보여 줄 이유. 문장은 화면이 정한다.
struct Failure: Error, Equatable {
    let reason: String
    init(_ reason: String) { self.reason = reason }
}

/// 바이트가 차례대로 오가는 연결. close()는 기다리던 읽기와 쓰기도 끝낸다.
protocol Stream: AnyObject, Sendable {
    func read(_ size: Int) async throws -> Data
    func write(_ data: Data) async throws

    /// 들어와 있는 것을 버린다. 연결이 끝났으면 오류를 낸다.
    func skip() async throws
    func close()
}

/// 기다리던 쪽이 그만둬도 시작한 읽기와 쓰기는 끝까지 하므로,
/// 보내던 중에 멈춰도 그다음에 보내는 취소가 반쯤 보낸 묶음과 섞이지 않는다.
final class Pipe: Sendable {
    private let stream: Stream
    private let reading = Turns()
    private let writing = Turns()

    init(_ stream: Stream) { self.stream = stream }

    func read<Value: Sendable>(_ work: @escaping @Sendable (Stream) async throws -> Value) async throws -> Value {
        try await reading.run { [stream] in try await work(stream) }
    }

    func write(_ work: @escaping @Sendable (Stream) async throws -> Void) async throws {
        try await writing.run { [stream] in try await work(stream) }
    }

    func close() { stream.close() }
}

// ===== 암호화 시작 =====

typealias Message = [String: Any]

enum Crypto {
    struct Keys {
        let sender: SymmetricKey
        let receiver: SymmetricKey
        let pin: String
    }

    static func random(_ size: Int) -> Data {
        SymmetricKey(size: SymmetricKeySize(bitCount: size * 8)).withUnsafeBytes { Data($0) }
    }

    static func parsePublic(_ bytes: Data) throws -> P256.KeyAgreement.PublicKey {
        // 곡선 위의 점이 아니면 CryptoKit이 거절한다
        guard bytes.count == 65, let key = try? P256.KeyAgreement.PublicKey(x963Representation: bytes) else { throw Violation("bad key") }
        return key
    }

    static func commitment(_ key: Data, _ nonce: Data) -> Data {
        Data(SHA256.hash(data: Data("PeerSend v2 commit".utf8) + key + nonce))
    }

    static func derive(_ key: P256.KeyAgreement.PrivateKey, _ peer: Data, _ transcript: Data) throws -> Keys {
        guard let secret = try? key.sharedSecretFromKeyAgreement(with: parsePublic(peer)) else { throw Violation("bad key") }
        let salt = Data(SHA256.hash(data: transcript))
        func expand(_ info: String, _ size: Int) -> SymmetricKey {
            secret.hkdfDerivedSymmetricKey(using: SHA256.self, salt: salt, sharedInfo: Data(info.utf8), outputByteCount: size)
        }
        let number = expand("PeerSend v2 pin", 4).withUnsafeBytes { $0.reduce(UInt32(0)) { $0 << 8 | UInt32($1) } }
        return Keys(sender: expand("PeerSend v2 sender", 32), receiver: expand("PeerSend v2 receiver", 32), pin: String(format: "%04d", number % 10000))
    }
}

func bigEndian(_ value: Int) -> Data { withUnsafeBytes(of: UInt32(value).bigEndian) { Data($0) } }
private func number(_ data: Data) -> Int { data.reduce(0) { $0 << 8 | Int($1) } }

func encode(_ message: Message) -> Data {
    (try? JSONSerialization.data(withJSONObject: message)) ?? Data()
}

/// 깊이 겹친 JSON은 해석하다가 스택이 넘쳐 앱이 꺼진다.
private func isShallow(_ body: Data) -> Bool {
    var depth = 0, quoted = false, escaped = false
    for byte in body {
        if quoted {
            if escaped { escaped = false } else if byte == UInt8(ascii: "\\") { escaped = true } else if byte == UInt8(ascii: "\"") { quoted = false }
            continue
        }
        switch byte {
        case UInt8(ascii: "\""): quoted = true
        case UInt8(ascii: "["), UInt8(ascii: "{"): depth += 1
        case UInt8(ascii: "]"), UInt8(ascii: "}"): depth -= 1
        default: break
        }
        if depth > 16 { return false }
    }
    return true
}

func parseJson(_ body: Data) throws -> Message {
    guard isShallow(body), let message = (try? JSONSerialization.jsonObject(with: body)) as? Message else { throw Violation("bad json") }
    return message
}

extension Dictionary where Key == String, Value == Any {
    func text(_ name: String) -> String { self[name] as? String ?? "" }

    /// 참·거짓과 소수는 정수로 보지 않는다.
    func integer(_ name: String) -> Int64? {
        guard let value = self[name] as? NSNumber, CFGetTypeID(value) != CFBooleanGetTypeID(), !CFNumberIsFloatType(value) else { return nil }
        return Int64(exactly: value)
    }

    fileprivate func bytes(_ name: String, _ size: Int) throws -> Data {
        guard let value = Data(base64Encoded: text(name)), value.count == size else { throw Violation("bad \(name)") }
        return value
    }
}

private func frame(_ message: Message) -> Data {
    let body = encode(message)
    return bigEndian(body.count) + body
}

private func readHello(_ pipe: Pipe) async throws -> (raw: Data, message: Message) {
    let raw = try await pipe.read { stream in
        let head = try await stream.read(4)
        let size = number(head)
        guard (1...Limits.hello).contains(size) else { throw Violation("bad hello size") }
        return try await head + stream.read(size)
    }
    return (raw, try parseJson(raw.dropFirst(4)))
}

final class SecureChannel: @unchecked Sendable {
    enum Kind: UInt8 { case json = 1, data = 2 }

    let pin: String
    private let pipe: Pipe
    private let sendKey: SymmetricKey
    private let receiveKey: SymmetricKey
    private var sent: UInt64 = 0 // Pipe가 차례대로 부르므로 잠그지 않는다
    private var received: UInt64 = 0

    init(_ pipe: Pipe, send: SymmetricKey, receive: SymmetricKey, pin: String) {
        (self.pipe, sendKey, receiveKey, self.pin) = (pipe, send, receive, pin)
    }

    private static func nonce(_ count: UInt64) throws -> AES.GCM.Nonce {
        try AES.GCM.Nonce(data: Data(count: 4) + withUnsafeBytes(of: count.bigEndian) { Data($0) })
    }

    func send(_ kind: Kind, _ body: Data) async throws {
        try await pipe.write { [self] stream in
            let box = try AES.GCM.seal(Data([kind.rawValue]) + body, using: sendKey, nonce: Self.nonce(sent))
            sent += 1
            try await stream.write(bigEndian(box.ciphertext.count + 16) + box.ciphertext + box.tag)
        }
    }

    func send(_ message: Message) async throws { try await send(.json, encode(message)) }

    func receive() async throws -> (kind: Kind, body: Data) {
        try await pipe.read { [self] stream in
            let size = number(try await stream.read(4))
            guard (17...Limits.plain + 16).contains(size) else { throw Violation("bad record size") }
            let sealed = try await stream.read(size)
            let count = received
            received += 1
            guard let box = try? AES.GCM.SealedBox(nonce: Self.nonce(count), ciphertext: sealed.dropLast(16), tag: sealed.suffix(16)),
                  let plain = try? AES.GCM.open(box, using: receiveKey), let first = plain.first else { throw Violation("bad record") }
            guard let kind = Kind(rawValue: first) else { throw Violation("bad record type") }
            return (kind, Data(plain.dropFirst()))
        }
    }

    func receiveJson() async throws -> Message {
        let (kind, body) = try await receive()
        guard kind == .json else { throw Violation("unexpected data") }
        return try parseJson(body)
    }

    /// 상대가 닫을 때까지 들어오는 것을 버린다.
    func drain() async throws {
        try await pipe.read { stream in
            while (try? await stream.skip()) != nil {}
        }
    }
}

func startSender(_ pipe: Pipe) async throws -> SecureChannel {
    let key = P256.KeyAgreement.PrivateKey(), nonce = Crypto.random(32)
    let mine = key.publicKey.x963Representation
    let first = frame(["peersend": Limits.version, "commit": Crypto.commitment(mine, nonce).base64EncodedString()])
    try await pipe.write { try await $0.write(first) }
    let (second, reply) = try await readHello(pipe)
    guard reply.integer("peersend") == Int64(Limits.version) else { throw Violation("different version") }
    let peer = try reply.bytes("key", 65)
    _ = try reply.bytes("nonce", 32)
    let third = frame(["key": mine.base64EncodedString(), "nonce": nonce.base64EncodedString()])
    let keys = try Crypto.derive(key, peer, first + second + third)
    try await pipe.write { try await $0.write(third) }
    return SecureChannel(pipe, send: keys.sender, receive: keys.receiver, pin: keys.pin)
}

func startReceiver(_ pipe: Pipe) async throws -> SecureChannel {
    let (first, hello) = try await readHello(pipe)
    guard hello.integer("peersend") == Int64(Limits.version) else { throw Violation("different version") }
    let commit = try hello.bytes("commit", 32)
    let key = P256.KeyAgreement.PrivateKey()
    let second = frame(["peersend": Limits.version, "key": key.publicKey.x963Representation.base64EncodedString(), "nonce": Crypto.random(32).base64EncodedString()])
    try await pipe.write { try await $0.write(second) }
    let (third, reveal) = try await readHello(pipe)
    let peer = try reveal.bytes("key", 65)
    guard Crypto.commitment(peer, try reveal.bytes("nonce", 32)) == commit else { throw Violation("bad commitment") }
    let keys = try Crypto.derive(key, peer, first + second + third)
    return SecureChannel(pipe, send: keys.receiver, receive: keys.sender, pin: keys.pin)
}

// ===== 상대가 보낸 이름과 목록 =====

struct FileItem: Equatable, Sendable {
    let name: String
    let size: Int64
}

struct Offer: Sendable {
    let name: String
    let os: String
    let files: [FileItem]
    var total: Int64 { files.reduce(0) { $0 + $1.size } }
}

// 글자 하나에 여러 문자가 묶일 수 있어서(Character) 문자(Scalar) 하나씩 본다
private typealias Scalars = ArraySlice<Unicode.Scalar>

private func string(_ scalars: some Sequence<Unicode.Scalar>) -> String {
    var view = String.UnicodeScalarView()
    view.append(contentsOf: scalars)
    return String(view)
}

private func trim(_ scalars: Scalars, _ unwanted: (Unicode.Scalar) -> Bool) -> Scalars {
    var rest = scalars.drop(while: unwanted)
    while let last = rest.last, unwanted(last) { rest.removeLast() }
    return rest
}

private func prefix(_ scalars: Scalars, bytes: Int) -> Scalars {
    var used = 0
    return scalars.prefix { scalar in
        used += String(scalar).utf8.count
        return used <= bytes
    }
}

private func visible(_ value: some Sequence<Unicode.Scalar>, _ limit: Int) -> Scalars {
    let hidden: Set<Unicode.GeneralCategory> = [.control, .format, .surrogate, .lineSeparator, .paragraphSeparator]
    let kept = ArraySlice(value.filter { !hidden.contains($0.properties.generalCategory) })
    return trim(prefix(trim(kept) { $0.properties.isWhitespace }, bytes: limit)) { $0.properties.isWhitespace }
}

/// 화면에 보여 줄 이름. 제어 문자와 글자 방향을 바꾸는 문자를 없앤다.
func cleanLabel(_ value: String, _ limit: Int = 60) -> String {
    string(visible(value.unicodeScalars.prefix(1000), limit))
}

private let reserved = Set(["con", "prn", "aux", "nul"] + (1...9).flatMap { ["com\($0)", "lpt\($0)"] })

/// 어느 운영체제에서도 저장 폴더를 벗어나지 않는 파일 이름
func cleanFilename(_ value: String) -> String {
    let last = value.unicodeScalars.suffix(1000).split(omittingEmptySubsequences: false) { $0 == "/" || $0 == "\\" }.last ?? []
    let composed = string(visible(last, 4000)).precomposedStringWithCanonicalMapping.unicodeScalars
    let name = trim(ArraySlice(composed.map { "<>:\"|?*".unicodeScalars.contains($0) ? "_" : $0 })) { $0 == " " || $0 == "." }
    var stem = name, suffix: Scalars = []
    if let dot = name.lastIndex(of: "."), string(name[(dot + 1)...]).utf8.count <= 20 {
        stem = name[..<dot]
        suffix = name[(dot + 1)...]
    }
    stem = prefix(stem, bytes: 180)
    while stem.last == " " || stem.last == "." { stem.removeLast() }
    var result = stem.isEmpty ? "file" : string(stem)
    if reserved.contains(string(trim(stem.prefix { $0 != "." }) { $0 == " " }).lowercased()) { result = "_" + result }
    return suffix.isEmpty ? result : result + "." + string(suffix)
}

private let systems: Set<String> = ["windows", "macos", "linux", "android", "ios", "ipados"]
func knownSystem(_ value: String) -> String { systems.contains(value) ? value : "" }

func parseOffer(_ message: Message) throws -> Offer {
    guard message.text("t") == "offer", let files = message["files"] as? [Any], (1...Limits.files).contains(files.count) else { throw Violation("bad offer") }
    let clean = try files.map { item -> FileItem in
        guard let item = item as? Message, let size = item.integer("size"), (0...Limits.size).contains(size) else { throw Violation("bad file") }
        return FileItem(name: cleanFilename(item.text("name")), size: size)
    }
    let name = cleanLabel(message.text("name"))
    let offer = Offer(name: name.isEmpty ? "?" : name, os: knownSystem(message.text("os")), files: clean)
    guard offer.total <= Limits.size else { throw Violation("bad file size") }
    return offer
}

func declineReason(_ message: Message) -> String {
    ["declined", "busy", "space", "timeout"].first { $0 == message.text("reason") } ?? "declined"
}
