import SwiftUI

enum SheetKind {
    case files, name, server
    case delete([Received], done: () -> Void)
}

struct PeerSendView: View {
    let state: AppState
    let actions: Actions
    @State var tab = 0
    @State var far = false
    @State private var sheet: SheetKind?

    var body: some View {
        ZStack {
            Tint.background.ignoresSafeArea()
            VStack(spacing: 0) {
                Group {
                    switch tab {
                    case 0: SendScreen(state: state, actions: actions, far: $far) { sheet = .files }
                    case 1: ReceivedScreen(state: state, actions: actions) { sheet = .delete($0, done: $1) }
                    default: SettingsScreen(state: state, actions: actions) { sheet = $0 }
                    }
                }
                .frame(maxWidth: 560, maxHeight: .infinity)
                if let notice = state.notice { Notice(result: notice, actions: actions) { tab = 1 }.frame(maxWidth: 560) }
                Tabs(selected: $tab, mark: state.update != nil)
            }
            .ignoresSafeArea(.keyboard)
            .accessibilityHidden(sheet != nil || state.request != nil)
            if let request = state.request {
                Incoming(request: request, actions: actions).id(request.id)
            } else if let sheet {
                let close = { self.sheet = nil }
                switch sheet {
                case .files: FilesSheet(state: state, actions: actions, close: close)
                case .name: NameSheet(name: state.name, actions: actions, close: close)
                case .server: ServerSheet(state: state, actions: actions, close: close)
                case .delete(let files, let done): DeleteSheet(files: files, actions: actions, done: done, close: close)
                }
            }
        }
        .dynamicTypeSize(...DynamicTypeSize.accessibility1)
        .onChange(of: state.request?.id) { if $0 != nil { sheet = nil } }
        .onChange(of: state.transfer == nil) { if !$0 { tab = 0 } }
    }
}

private struct Tabs: View {
    @Binding var selected: Int
    let mark: Bool

    var body: some View {
        HStack(spacing: 0) {
            ForEach(Array([(Glyph.send, t.send), (.download, t.received), (.settings, t.settings)].enumerated()), id: \.offset) { at, item in
                let tint = at == selected ? Tint.blue : Tint.sub
                Button { selected = at } label: {
                    VStack(spacing: 4) {
                        Icon(item.0, 24, tint).overlay(alignment: .topTrailing) {
                            if at == 2, mark { Circle().fill(Tint.orange).frame(width: 8, height: 8) }
                        }
                        Words(item.1, 13, bold: true, tint: tint, lines: 1)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.top, 10)
                    .padding(.bottom, 6)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(at == selected ? .isSelected : [])
                .accessibilityIdentifier("tab\(at)")
            }
        }
        .frame(maxWidth: 560)
        .frame(maxWidth: .infinity)
        .background(Tint.card.ignoresSafeArea(edges: .bottom))
        .overlay(alignment: .top) { Tint.line.frame(height: 1) }
    }
}

/// 끝난 일을 알린다. 잘된 일은 잠시 뒤 스스로 사라진다.
private struct Notice: View {
    let result: Finished
    let actions: Actions
    let see: () -> Void

    var body: some View {
        let good = result.error.isEmpty
        HStack(spacing: 12) {
            Icon(good ? .check : .alert, 22, good ? Tint.good : Tint.bad)
            VStack(alignment: .leading, spacing: 2) {
                Words(!good ? t.error(result.error) : result.sending ? t.sent(result.peer, result.count) : t.receivedFrom(result.peer, result.count), 15, bold: true)
                if !good, !result.sending, result.count > 0 { Words(t.partly(result.count), 14, tint: Tint.sub) }
            }
            .padding(.vertical, 6)
            .frame(maxWidth: .infinity, alignment: .leading)
            if !result.sending, result.count > 0 {
                Link(t.see) {
                    see()
                    actions.closeNotice()
                }
            }
            CloseButton { actions.closeNotice() }
        }
        .padding(EdgeInsets(top: 8, leading: 16, bottom: 8, trailing: 6))
        .bordered()
        .padding(.horizontal, 20)
        .padding(.bottom, 12)
        .task(id: result) {
            guard good else { return }
            try? await Task.sleep(nanoseconds: 8_000_000_000)
            if !Task.isCancelled { actions.closeNotice() }
        }
    }
}

// ===== 보내기 =====

private struct SendScreen: View {
    let state: AppState
    let actions: Actions
    @Binding var far: Bool
    let editFiles: () -> Void
    @State private var picked: String?

    var body: some View {
        let peer = state.peers.first { $0.id == picked }
        VStack(spacing: 14) {
            Title(text: t.send) { Words(state.name, 15, tint: Tint.sub, lines: 1).frame(maxWidth: 180, alignment: .trailing) }
            if let transfer = state.transfer {
                ScrollView { Moving(transfer: transfer, actions: actions) }
            } else {
                Segments(labels: [t.nearby, t.far], selected: Binding { far ? 1 : 0 } set: { far = $0 == 1 })
                if far {
                    ScrollView { Far(state: state, actions: actions, addFiles: editFiles) }.scrollDismissesKeyboard(.interactively)
                } else if state.peers.isEmpty {
                    Empty(text: state.blocked ? t.networkOff : t.noPeers) {
                        if state.blocked { Link(t.openSettings) { actions.openSettings() } } else { Link(t.refresh) { actions.search() } }
                    }
                } else {
                    ScrollView {
                        LazyVStack(spacing: 12) { ForEach(state.peers) { row($0) } }
                    }
                }
                Chosen(state: state, actions: actions, edit: editFiles)
                if !far {
                    Action(peer.map { t.sendTo($0.name) } ?? (state.files.isEmpty ? t.send : t.pickPeer), wide: true) { peer.map(actions.send(to:)) }
                        .disabled(peer == nil || state.files.isEmpty || state.adding)
                }
            }
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 14)
    }

    private func row(_ peer: Peer) -> some View {
        let on = peer.id == picked
        return Button { picked = peer.id } label: {
            HStack(spacing: 13) {
                Badge(glyph: .device(peer.os), orange: Glyph.device(peer.os) == .phone)
                Labels(title: peer.name, detail: Texts.systems[peer.os])
                if on { Icon(.check, 22) }
            }
            .padding(14)
            .bordered(on ? Tint.blueSoft : Tint.card, on ? Tint.blue : Tint.line, width: on ? 2 : 1)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(on ? .isSelected : [])
    }
}

/// 보낼 파일 칸
private struct Chosen: View {
    let state: AppState
    let actions: Actions
    let edit: () -> Void

    var body: some View {
        Group {
            if state.files.isEmpty {
                Pickers(busy: state.adding) { actions.pick(photos: $0) }
            } else {
                let media = state.files.allSatisfy(\.media)
                HStack(spacing: 13) {
                    Badge(glyph: media ? .image : .file)
                    Labels(title: state.adding ? t.adding : state.files.count == 1 ? state.files[0].name : media ? t.photos(state.files.count) : t.count(state.files.count),
                           detail: t.size(state.files.reduce(0) { $0 + $1.size }))
                    Link(t.change, action: edit)
                }
            }
        }
        .card(14)
    }
}

private struct Pickers: View {
    var busy = false
    let pick: (Bool) -> Void

    var body: some View {
        HStack(spacing: 10) {
            ForEach([true, false], id: \.self) { photos in
                Button { pick(photos) } label: {
                    HStack(spacing: 9) {
                        Icon(photos ? .image : .file, 22, Tint.blue)
                        Words(busy ? t.adding : photos ? t.photosAndVideos : t.otherFiles, 15, bold: true, tint: Tint.blue, lines: 1)
                    }
                    .padding(.horizontal, 10)
                    .frame(maxWidth: .infinity, minHeight: 54)
                    .background(Tint.blueSoft, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .disabled(busy)
            }
        }
    }
}

private struct FilesSheet: View {
    let state: AppState
    let actions: Actions
    let close: () -> Void

    var body: some View {
        Sheet(close: close) {
            HStack {
                Words(t.files, 20, bold: true).frame(maxWidth: .infinity, alignment: .leading)
                if !state.files.isEmpty { Link(t.clear, tint: Tint.bad) { actions.clearFiles() } }
            }
            Pickers {
                close()
                actions.pick(photos: $0)
            }
            if !state.files.isEmpty {
                ScrollView {
                    LazyVStack(spacing: 0) {
                        ForEach(state.files) { file in
                            HStack(spacing: 12) {
                                Labels(title: file.name, detail: t.size(file.size))
                                CloseButton(label: t.remove(file.name)) { actions.removeFile(file.id) }
                            }
                            .frame(minHeight: 56)
                        }
                    }
                }
                .frame(height: min(CGFloat(state.files.count) * 60, 320))
            }
            HStack {
                Spacer()
                Action(t.done, action: close)
            }
        }
    }
}

private struct Far: View {
    let state: AppState
    let actions: Actions
    let addFiles: () -> Void
    @State private var code = ""
    @FocusState private var focused: Bool

    var body: some View {
        if state.remote {
            VStack(spacing: 14) {
                mine
                theirs
            }
        } else {
            VStack(spacing: 14) {
                Words(t.off, 15, tint: Tint.sub, align: .center)
                Action(t.turnOn) { actions.setRemote(true) }
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 12)
            .card()
        }
    }

    private var mine: some View {
        VStack(spacing: 2) {
            if let code = state.tunnel.code {
                Words(t.myCode, 14, tint: Tint.sub)
                Words("\(code.prefix(3)) \(code.suffix(3))", 44, bold: true, lines: 1).monospacedDigit().minimumScaleFactor(0.6)
                    .accessibilityLabel(code.map(String.init).joined(separator: " ")).accessibilityIdentifier("code")
            } else {
                Words(t.remoteError(state.tunnel.error), 15, tint: ["", "connect"].contains(state.tunnel.error) ? Tint.sub : Tint.bad, align: .center)
            }
        }
        .frame(maxWidth: .infinity, minHeight: 84)
        .card(20)
    }

    private var theirs: some View {
        VStack(alignment: .leading, spacing: 14) {
            Words(t.peerCode, bold: true).accessibilityHidden(true)
            ZStack {
                HStack(spacing: 8) {
                    ForEach(0..<6, id: \.self) { at in
                        let on = focused && at == min(code.count, 5)
                        Words(String(code.dropFirst(at).prefix(1)), 24, bold: true)
                            .frame(maxWidth: .infinity, minHeight: 52)
                            .bordered(Tint.card, on ? Tint.blue : Tint.line, width: on ? 2 : 1, radius: 10)
                    }
                }
                .accessibilityHidden(true)
                // 보이지 않는 입력 칸이 위에 있다
                TextField("", text: $code).keyboardType(.numberPad).focused($focused).foregroundColor(.clear).tint(.clear)
                    .frame(maxWidth: .infinity, minHeight: 52).contentShape(Rectangle()).onTapGesture { focused = true }
                    .accessibilityLabel(t.peerCode).accessibilityIdentifier("peerCode")
            }
            HStack {
                Spacer()
                Action(t.connect) {
                    focused = false
                    if state.files.isEmpty { addFiles() } else { actions.send(code: code) }
                }
                .disabled(code.count != 6 || state.adding)
            }
        }
        .card(20)
        .onChange(of: code) { value in
            let digits = String(value.filter { ("0"..."9").contains($0) }.prefix(6))
            if digits != value { code = digits }
            if digits.count == 6 { focused = false }
        }
    }
}

private struct Moving: View {
    let transfer: Transfer
    let actions: Actions

    var body: some View {
        let part = transfer.total > 0 ? min(1, max(0, Double(transfer.done) / Double(transfer.total))) : 0
        let theirs = Glyph.device(transfer.os)
        VStack(alignment: .leading, spacing: 18) {
            Words(transfer.sending ? t.sendingTo(transfer.peer) : t.receivingFrom(transfer.peer), 17, bold: true, lines: 2)
            HStack(spacing: 14) {
                Badge(glyph: transfer.sending ? .phone : theirs)
                GeometryReader { space in
                    ZStack(alignment: .leading) {
                        Capsule().fill(Tint.line)
                        Capsule().fill(LinearGradient(colors: [Tint.blue, Tint.orange], startPoint: .leading, endPoint: .trailing)).frame(width: space.size.width * part)
                    }
                }
                .frame(height: 9)
                .accessibilityElement()
                .accessibilityValue("\(Int(part * 100))%")
                Badge(glyph: transfer.sending ? theirs : .phone, orange: true)
            }
            if transfer.phase == .moving {
                HStack {
                    Words("\(Int(part * 100))%", 40, bold: true, lines: 1).monospacedDigit()
                    Spacer()
                    VStack(alignment: .trailing, spacing: 2) {
                        if let remaining = transfer.remaining { Words(t.left(t.duration(remaining)), bold: true) }
                        if transfer.speed > 0 { Words(t.perSecond(t.size(transfer.speed)), 14, tint: Tint.sub) }
                    }
                }
                Words(t.position(transfer.file, transfer.index, transfer.count), 14, tint: Tint.sub, lines: 2)
            } else {
                Words(transfer.phase == .connecting ? t.connecting : transfer.phase == .saving ? t.saving : t.waiting, tint: Tint.sub)
            }
            if !transfer.pin.isEmpty, transfer.phase == .waiting { Pin(pin: transfer.pin) }
            HStack {
                Spacer()
                Action(t.stop, look: .plain) { actions.cancel() }
            }
        }
        .card(20)
    }
}

private struct Pin: View {
    let pin: String

    var body: some View {
        HStack {
            Words(t.pin, 15, tint: Tint.sub)
            Spacer()
            Words("\(pin.prefix(2)) \(pin.suffix(2))", 23, bold: true)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 13)
        .background(Tint.background, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .accessibilityElement(children: .combine)
    }
}

private struct Incoming: View {
    let request: Request
    let actions: Actions

    var body: some View {
        Sheet(edge: Tint.orange) {
            HStack(spacing: 13) {
                Badge(glyph: .device(request.os), orange: true)
                VStack(alignment: .leading, spacing: 2) {
                    Words(t.incoming(request.name), 19, bold: true, lines: 2)
                    Words("\(t.andMore(request.files[0].name, request.files.count)) · \(t.size(request.total))", 14, tint: Tint.sub, lines: 2)
                }
            }
            Pin(pin: request.pin)
            HStack(spacing: 12) {
                Action(t.reject, look: .plain, wide: true) { actions.answer(false) }
                Action(t.accept, wide: true) { actions.answer(true) }
            }
        }
    }
}
