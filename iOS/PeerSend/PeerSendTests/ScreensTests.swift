import SwiftUI
import XCTest
@testable import PeerSend

/// 화면을 여러 상태로 그린다. PEERSEND_SHOTS에 폴더를 넣으면 그림을 남긴다.
@MainActor
final class ScreensTests: XCTestCase {
    private final class Nothing: Actions {
        func pick(photos: Bool) {}
        func removeFile(_ id: String) {}
        func clearFiles() {}
        func search() {}
        func send(to peer: Peer) {}
        func send(code: String) {}
        func answer(_ accept: Bool) {}
        func cancel() {}
        func closeNotice() {}
        func open(_ file: Received) {}
        func share(_ files: [Received]) {}
        func delete(_ files: [Received]) {}
        func refreshReceived() {}
        func rename(_ name: String) {}
        func pickFolder() {}
        func turnOnNotifications() {}
        func openSettings() {}
        func setRemote(_ on: Bool) {}
        func setServer(_ address: String, key: String?) -> Bool { true }
        func update() {}
    }

    private let actions = Nothing()
    private var base: AppState {
        var state = AppState()
        state.name = "내 iPhone"
        state.peers = [("a", "서재 PC", "windows"), ("b", "거실 노트북", "macos"), ("c", "아이패드", "ipados")].map { Peer(id: $0, name: $1, os: $2, endpoint: .hostPort(host: "127.0.0.1", port: 1)) }
        state.files = (0..<24).map { Outgoing(id: "\($0)", name: "제주도_\($0).jpg", size: 6_170_000, media: true, url: URL(fileURLWithPath: "/x/\($0)")) }
        state.tunnel = TunnelState(code: "483920")
        func file(_ name: String, _ size: Int64, _ media: Bool, _ sender: String, _ ago: Double) -> Received { Received(url: URL(fileURLWithPath: "/x/\(name)"), size: size, media: media, sender: sender, time: Date() - ago) }
        state.received = (0..<7).map { file("사진\($0).jpg", 1, true, "", 0) } + [file("일정표.pdf", 1_200_000, false, "서재 PC", 0), file("아주 길고 길어서 한 줄에 다 들어가지 않는 이름의 회의 자료 최종본.docx", 48_000_000, false, "거실 노트북", 86400)]
        return state
    }

    private var moving: Transfer {
        Transfer(sending: true, peer: "서재 PC", os: "windows", phase: .moving, count: 24, total: 148_000_000, pin: "7104", index: 15, file: "제주도_15.jpg", done: 91_800_000, speed: 4_700_000, remaining: 12)
    }

    private func shot(_ name: String, tab: Int = 0, far: Bool = false, size: CGSize = CGSize(width: 390, height: 844), dark: Bool = false, letters: DynamicTypeSize = .large, _ edit: (inout AppState) -> Void = { _ in }) async throws {
        var state = base
        edit(&state)
        try await shot(name, size, dark, PeerSendView(state: state, actions: actions, tab: tab, far: far).environment(\.dynamicTypeSize, letters))
    }

    private func shot(_ name: String, _ size: CGSize, _ dark: Bool, _ view: some View) async throws {
        let window = UIWindow(frame: CGRect(origin: .zero, size: size))
        window.windowScene = UIApplication.shared.connectedScenes.first as? UIWindowScene
        window.overrideUserInterfaceStyle = dark ? .dark : .light
        window.rootViewController = UIHostingController(rootView: view)
        window.makeKeyAndVisible()
        try await Task.sleep(nanoseconds: 600_000_000)
        let image = UIGraphicsImageRenderer(bounds: window.bounds).image { _ in window.drawHierarchy(in: window.bounds, afterScreenUpdates: true) }
        window.isHidden = true
        XCTAssertGreaterThan(image.size.width, 0)
        if let folder = ProcessInfo.processInfo.environment["PEERSEND_SHOTS"] { try image.pngData()?.write(to: URL(fileURLWithPath: "\(folder)/\(name).png")) }
    }

    func testSending() async throws {
        try await shot("send")
        try await shot("code", far: true)
        try await shot("moving") { $0.transfer = moving }
        try await shot("waiting") {
            $0.transfer = moving
            $0.transfer?.phase = .waiting
            $0.transfer?.done = 0
        }
        try await shot("empty") {
            $0.peers = []
            $0.files = []
            $0.notice = Finished(sending: false, peer: "서재 PC", error: "lost", count: 2)
        }
        try await shot("off", far: true) {
            $0.remote = false
            $0.files = []
        }
    }

    func testReceiving() async throws {
        try await shot("request") {
            $0.request = Request(id: "r", name: "거실 노트북", os: "macos", remote: false, pin: "7104", files: [FileItem(name: "회의록.docx", size: 1), FileItem(name: "b", size: 1), FileItem(name: "c", size: 1)], total: 64_000_000)
        }
        try await shot("received-dark", tab: 1, dark: true)
        try await shot("received-empty", tab: 1) { $0.received = [] }
    }

    func testSettings() async throws {
        try await shot("settings", tab: 2) { $0.update = URL(string: "https://example.com") }
        try await shot("server", CGSize(width: 390, height: 844), false, ServerSheet(state: { var s = base; s.ownServer = "my.example.com"; s.hasKey = true; return s }(), actions: actions, close: {}))
    }

    func testSmallPhoneAndLargeLetters() async throws {
        let small = CGSize(width: 320, height: 568)
        try await shot("small", size: small, letters: .xxLarge) { $0.notice = Finished(sending: true, peer: "서재 PC", error: "", count: 24) }
        try await shot("small-moving", size: small, letters: .xxLarge) { $0.transfer = moving }
    }

    func testDirectionWords() {
        XCTAssertEqual(["서재 PC", "휴대폰", "노트북", "교실", "iPhone", "방 3", "방 1", ""].map(toward), ["로", "으로", "으로", "로", "으로", "으로", "로", "로"])
        let ko = Texts(ko: true)
        XCTAssertEqual([ko.size(999), ko.size(1_200_000), ko.size(64_000_000), ko.duration(59), ko.duration(3700)], ["999 B", "1.2 MB", "64 MB", "59초", "1시간 2분"])
    }
}
