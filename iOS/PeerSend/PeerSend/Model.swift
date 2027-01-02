import Combine
import Network
import PhotosUI
import SwiftUI

struct AppState {
    var name = ""
    var peers: [Peer] = []
    var blocked = false
    var remote = true
    var ownServer = ""
    var hasKey = false
    var tunnel = TunnelState()
    var files: [Outgoing] = []
    var adding = false
    var request: Request?
    var transfer: Transfer?
    var notice: Finished?
    var received: [Received] = []
    var folder = "PeerSend"
    var notifications = true
    var update: URL?
}

/// 화면이 할 수 있는 일
@MainActor
protocol Actions: AnyObject {
    func pick(photos: Bool)
    func removeFile(_ id: String)
    func clearFiles()
    func search()
    func send(to peer: Peer)
    func send(code: String)
    func answer(_ accept: Bool)
    func cancel()
    func closeNotice()
    func open(_ file: Received)
    func share(_ files: [Received])
    func delete(_ files: [Received])
    func refreshReceived()
    func rename(_ name: String)
    func pickFolder()
    func turnOnNotifications()
    func openSettings()
    func setRemote(_ on: Bool)

    /// key가 nil이면 저장된 키를 그대로 쓴다. 주소가 틀리면 false
    func setServer(_ address: String, key: String?) -> Bool
    func update()
}

/// 화면이 바뀌거나 사라져도 남아 있는 상태
@MainActor
final class Model: ObservableObject, Actions {
    static let os = UIDevice.current.userInterfaceIdiom == .pad ? "ipados" : "ios"

    @Published private(set) var state = AppState()
    @Published var pickingPhotos = false
    @Published var importing = false
    @Published var preview: URL?
    private(set) var importingFolder = false

    private let preferences = Preferences()
    private var files: Files!
    private var engine: Engine!
    private var discovery: Discovery!
    private var listener: TunnelListener?
    private var running = false
    private var visible = true
    private var sending: [Outgoing] = []
    private var target: Peer?
    private var adding = 0
    private var background = UIBackgroundTaskIdentifier.invalid
    private var leaving: Task<Void, Never>?
    private var watching: [AnyCancellable] = []

    init() {
        files = Files(bookmark: preferences.folder) { [weak self] in Task { await self?.refreshReceived() } }
        engine = Engine(store: files, os: Self.os, name: { [preferences] in preferences.name })
        discovery = Discovery { [weak self] peers, blocked in
            self?.state.peers = peers
            self?.state.blocked = blocked
        }
        engine.changed = { [weak self] in self?.follow() }
        engine.finished = { [weak self] in self?.ended($0) }
        showSettings()
        refreshReceived()
        let center = NotificationCenter.default
        watching = [
            center.publisher(for: UIApplication.didBecomeActiveNotification).sink { [weak self] _ in MainActor.assumeIsolated { self?.arrive() } },
            center.publisher(for: UIApplication.didEnterBackgroundNotification).sink { [weak self] _ in MainActor.assumeIsolated { self?.leave() } },
        ]
        Task { await checkUpdate() }
    }

    private func showSettings() {
        state.name = preferences.name
        state.remote = preferences.remote
        state.ownServer = preferences.ownServer
        state.hasKey = !preferences.key.isEmpty
        state.folder = files.folderName ?? "PeerSend"
    }

    private func follow() {
        if let request = engine.request, request != state.request {
            state.notice = nil
            if !visible { Notifications.ask(request) }
        } else if engine.request == nil, state.request != nil {
            Notifications.clear(["request"])
        }
        state.request = engine.request
        state.transfer = engine.transfer
        UIApplication.shared.isIdleTimerDisabled = engine.transfer != nil || engine.request != nil
    }

    private func ended(_ result: Finished) {
        if result.sending, result.error.isEmpty { // 보내는 동안 더한 파일은 남긴다
            state.files.removeAll { sending.contains($0) }
            Files.forget(sending)
        }
        if result.sending, result.error == "connect", let target { discovery.forget(target.id) }
        state.notice = result
        if !visible { Notifications.finished(result) }
    }

    // ===== 켜고 끄기 =====

    private func arrive() {
        visible = true
        leaving?.cancel()
        endBackground()
        Notifications.clear()
        Task { state.notifications = await Notifications.allowed() }
        if running { listener?.retry() } else { start() }
    }

    private func start() {
        running = true
        discovery.start()
        announce()
        startTunnel()
    }

    private func announce() {
        Task { _ = try? await engine.listen(service: discovery.service(name: preferences.name, os: Self.os)) }
    }

    /// iOS는 앱을 떠나고 30초쯤 뒤에 멈춘다. 그 전에 스스로 꺼서 다른 기기의 목록에 남지 않게 한다.
    private func leave() {
        visible = false
        endBackground()
        background = UIApplication.shared.beginBackgroundTask { [weak self] in
            MainActor.assumeIsolated { self?.stop() }
        }
        leaving = Task {
            try? await Task.sleep(nanoseconds: 20_000_000_000)
            while !Task.isCancelled, state.transfer != nil || state.request != nil { try? await Task.sleep(nanoseconds: 500_000_000) }
            if !Task.isCancelled { stop() }
        }
    }

    private func stop() {
        leaving?.cancel()
        running = false
        engine.cancel()
        if let request = state.request { engine.answer(request.id, false) }
        engine.stopListening()
        discovery.stop()
        listener?.stop()
        state.tunnel = TunnelState()
        Task { // 취소를 상대에게 알릴 틈을 준다
            try? await Task.sleep(nanoseconds: 1_000_000_000)
            if !visible { endBackground() }
        }
    }

    private func endBackground() {
        if background != .invalid { UIApplication.shared.endBackgroundTask(background) }
        background = .invalid
    }

    private func startTunnel() {
        guard preferences.remote else { return }
        let current = listener ?? TunnelListener(server: preferences.server, key: preferences.key, changed: { [weak self] in self?.state.tunnel = $0 },
                                                 incoming: { [engine] in await engine?.remote($0) })
        listener = current
        current.start()
    }

    private func restartTunnel() {
        listener?.stop()
        listener = nil
        state.tunnel = TunnelState()
        startTunnel()
        showSettings()
    }

    // ===== 보내기 =====

    func pick(photos: Bool) {
        importingFolder = false
        if photos { pickingPhotos = true } else { importing = true }
    }

    private func add(_ count: Int, _ load: @escaping (Int) async -> Outgoing?) {
        guard count > 0 else { return }
        adding += 1
        state.adding = true
        state.notice = nil
        Task {
            var problem: String?
            for at in 0..<count {
                if state.files.count >= Limits.files {
                    problem = "files"
                    break
                }
                guard let file = await load(at) else {
                    problem = "file"
                    continue
                }
                if state.files.contains(where: { $0.id == file.id }) { continue }
                state.files.append(file)
            }
            adding -= 1
            state.adding = adding > 0
            if let problem { state.notice = Finished(sending: true, peer: "", error: problem, count: 0) }
        }
    }

    func add(_ urls: [URL]) {
        add(urls.count) { at in await Task.detached { Files.outgoing(urls[at]) }.value }
    }

    func add(_ items: [PhotosPickerItem]) {
        add(items.count) { at in
            guard let picked = try? await items[at].loadTransferable(type: PickedMedia.self) else { return nil }
            return Files.outgoing(picked.url)
        }
    }

    func removeFile(_ id: String) {
        Files.forget(state.files.filter { $0.id == id })
        state.files.removeAll { $0.id == id }
    }

    func clearFiles() {
        Files.forget(state.files)
        state.files = []
    }

    func search() { discovery.start() }

    private func send(_ peer: Peer?, _ start: () throws -> Void) {
        state.notice = nil
        do {
            try start()
            (sending, target) = (state.files, peer)
        } catch {
            state.notice = Finished(sending: true, peer: "", error: (error as? Failure)?.reason ?? "", count: 0)
        }
    }

    func send(to peer: Peer) { send(peer) { try engine.send(state.files, to: peer) } }

    func send(code: String) {
        send(nil) {
            if code == state.tunnel.code { throw Failure("own_code") }
            try engine.send(state.files, code: code, server: preferences.server, key: preferences.key)
        }
    }

    func answer(_ accept: Bool) {
        if let request = state.request { engine.answer(request.id, accept) }
    }

    func cancel() { engine.cancel() }
    func closeNotice() { state.notice = nil }

    // ===== 받은 파일 =====

    func refreshReceived() {
        Task {
            let list = await Task.detached { [files] in files!.received() }.value
            if list != state.received { state.received = list }
        }
    }

    func open(_ file: Received) { preview = file.url }

    func share(_ files: [Received]) {
        guard var top = UIApplication.shared.connectedScenes.compactMap({ ($0 as? UIWindowScene)?.keyWindow?.rootViewController }).first else { return }
        while let next = top.presentedViewController { top = next }
        let sheet = UIActivityViewController(activityItems: files.map(\.url), applicationActivities: nil)
        sheet.popoverPresentationController?.sourceView = top.view
        sheet.popoverPresentationController?.sourceRect = CGRect(x: top.view.bounds.midX, y: top.view.bounds.maxY - 100, width: 1, height: 1)
        top.present(sheet, animated: true)
    }

    func delete(_ list: [Received]) {
        files.delete(list)
        refreshReceived()
    }

    // ===== 설정 =====

    func rename(_ name: String) {
        preferences.name = name
        showSettings()
        announce()
    }

    func pickFolder() {
        importingFolder = true
        importing = true
    }

    func setFolder(_ folder: URL) {
        guard let bookmark = Files.bookmark(folder) else { return }
        preferences.folder = bookmark
        files.open(bookmark)
        showSettings()
        refreshReceived()
    }

    func turnOnNotifications() {
        Task {
            state.notifications = await Notifications.turnOn()
            if !state.notifications { openSettings() } // 한 번 거절하면 앱이 다시 물을 수 없다
        }
    }

    func openSettings() {
        if let url = URL(string: UIApplication.openSettingsURLString) { UIApplication.shared.open(url) }
    }

    func setRemote(_ on: Bool) {
        preferences.remote = on
        restartTunnel()
    }

    func setServer(_ address: String, key: String?) -> Bool {
        let blank = address.trimmingCharacters(in: .whitespaces).isEmpty
        guard let server = blank ? "" : cleanServer(address) else { return false }
        if server != preferences.ownServer, key == nil { preferences.key = "" } // 다른 서버에 이 키를 보내지 않는다
        preferences.ownServer = server
        if let key { preferences.key = key.trimmingCharacters(in: .whitespacesAndNewlines) }
        restartTunnel()
        return true
    }

    func update() {
        if let url = state.update { UIApplication.shared.open(url) }
    }

    private func checkUpdate() async {
        struct Answer: Decodable {
            struct Result: Decodable { let version: String }
            let results: [Result]
        }
        guard let bundle = Bundle.main.bundleIdentifier, let mine = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String,
              let lookup = URL(string: "https://itunes.apple.com/lookup?bundleId=\(bundle)"), let (data, _) = try? await URLSession.shared.data(from: lookup),
              let latest = try? JSONDecoder().decode(Answer.self, from: data).results.first?.version else { return }
        if latest.compare(mine, options: .numeric) == .orderedDescending { state.update = URL(string: "https://apps.apple.com/app/id6761671034") }
    }
}
