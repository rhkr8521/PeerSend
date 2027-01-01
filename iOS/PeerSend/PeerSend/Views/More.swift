import QuickLookThumbnailing
import SwiftUI

// ===== 받은 파일 =====

struct ReceivedScreen: View {
    let state: AppState
    let actions: Actions
    let askDelete: ([Received], @escaping () -> Void) -> Void
    @State private var kind = 0
    @State private var selecting = false
    @State private var chosen: Set<String> = []

    var body: some View {
        let files = state.received.filter { kind == 0 || $0.media == (kind == 1) }
        let picked = files.filter { chosen.contains($0.id) }
        VStack(spacing: 14) {
            Title(text: t.received) {
                if !files.isEmpty {
                    Link(selecting ? t.cancel : t.select) {
                        selecting.toggle()
                        chosen = []
                    }
                }
            }
            Segments(labels: [t.all, t.photo, t.document], selected: $kind)
            if files.isEmpty {
                Empty(text: t.nothing) {}
            } else {
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 10) {
                        ForEach(days(files), id: \.day) { day, list in
                            Words(name(day), bold: true).padding(.top, 2).accessibilityAddTraits(.isHeader)
                            let media = list.filter(\.media)
                            if !media.isEmpty {
                                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8), count: 3), spacing: 8) { ForEach(media) { tile($0) } }
                            }
                            ForEach(list.filter { !$0.media }) { row($0) }
                        }
                    }
                }
            }
            if selecting {
                HStack(spacing: 10) {
                    Words(t.count(picked.count), 15, tint: Tint.sub)
                    Spacer()
                    Group {
                        Action(t.delete, look: .danger) { askDelete(picked) { selecting = false } }
                        Action(t.share) { actions.share(picked) }
                    }
                    .disabled(picked.isEmpty)
                }
            }
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 14)
        .onAppear { actions.refreshReceived() }
    }

    private func days(_ files: [Received]) -> [(day: Date, list: [Received])] {
        Dictionary(grouping: files) { Calendar.current.startOfDay(for: $0.time) }.sorted { $0.key > $1.key }.map { ($0.key, $0.value) }
    }

    private func name(_ day: Date) -> String {
        if Calendar.current.isDateInToday(day) { return t.today }
        if Calendar.current.isDateInYesterday(day) { return t.yesterday }
        return day.formatted(.dateTime.year().month(.wide).day().locale(t.locale))
    }

    private func gestures(_ file: Received, _ view: some View) -> some View {
        view.contentShape(Rectangle())
            .onTapGesture {
                if selecting { chosen.formSymmetricDifference([file.id]) } else { actions.open(file) }
            }
            .onLongPressGesture {
                guard !selecting else { return }
                selecting = true
                chosen = [file.id]
            }
            .accessibilityElement(children: .combine)
            .accessibilityAddTraits(selecting && chosen.contains(file.id) ? [.isButton, .isSelected] : .isButton)
    }

    private func tile(_ file: Received) -> some View {
        gestures(file, Thumbnail(file: file).overlay(alignment: .topTrailing) { if selecting { Mark(on: chosen.contains(file.id)).padding(6) } })
            .accessibilityLabel(file.name)
    }

    private func row(_ file: Received) -> some View {
        gestures(file, HStack(spacing: 13) {
            Badge(glyph: .file)
            Labels(title: file.name, detail: [t.size(file.size), file.sender].filter { !$0.isEmpty }.joined(separator: " · "))
            if selecting { Mark(on: chosen.contains(file.id)) }
        }.card(14))
    }
}

private struct Mark: View {
    let on: Bool

    var body: some View {
        Circle().fill(on ? Tint.blue : Tint.line).frame(width: 20, height: 20).overlay { if on { Icon(.check, 15, Tint.onBlue) } }
            .padding(2).background(Tint.card, in: Circle())
    }
}

private struct Thumbnail: View {
    private static let cache = NSCache<NSString, UIImage>()
    let file: Received
    @State private var picture: UIImage?
    @Environment(\.displayScale) private var scale

    var body: some View {
        Tint.blueSoft.aspectRatio(1, contentMode: .fit)
            .overlay { if let picture { Image(uiImage: picture).resizable().scaledToFill() } }
            .overlay { if picture == nil || file.video { Icon(file.video ? .video : .image, 28, picture == nil ? Tint.blue : .white) } }
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            .task(id: file.id) {
                picture = Self.cache.object(forKey: file.id as NSString)
                guard picture == nil else { return }
                let request = QLThumbnailGenerator.Request(fileAt: file.url, size: CGSize(width: 180, height: 180), scale: scale, representationTypes: .thumbnail)
                guard let made = try? await QLThumbnailGenerator.shared.generateBestRepresentation(for: request).uiImage else { return }
                Self.cache.setObject(made, forKey: file.id as NSString)
                picture = made
            }
    }
}

struct DeleteSheet: View {
    let files: [Received]
    let actions: Actions
    let done: () -> Void
    let close: () -> Void

    var body: some View {
        Sheet(close: close) {
            Words(t.deleteAll(files.count), 18, bold: true)
            Buttons(yes: t.delete, look: .danger, onNo: close) {
                actions.delete(files)
                done()
                close()
            }
        }
    }
}

// ===== 설정 =====

private struct Setting<Trailing: View>: View {
    let title: String
    var detail: String?
    @ViewBuilder var trailing: Trailing

    var body: some View {
        HStack(spacing: 10) {
            Labels(title: title, detail: detail)
            trailing
        }
        .frame(minHeight: 64)
    }
}

struct SettingsScreen: View {
    let state: AppState
    let actions: Actions
    let show: (SheetKind) -> Void
    @Environment(\.openURL) private var openURL

    var body: some View {
        ScrollView {
            VStack(spacing: 14) {
                Title(text: t.settings) {}
                if state.update != nil { Setting(title: t.newVersion) { Link(t.update) { actions.update() } }.rows() }
                VStack(spacing: 0) {
                    Setting(title: t.name, detail: state.name) { Link(t.change) { show(.name) }.accessibilityIdentifier("name") }
                    Setting(title: t.folder, detail: state.folder) { Link(t.change) { actions.pickFolder() } }
                    Setting(title: t.notify) {
                        if state.notifications { value(t.on) } else { Link(t.turnOn) { actions.turnOnNotifications() } }
                    }
                }
                .rows()
                VStack(spacing: 0) {
                    Setting(title: t.remote) {
                        Toggle(t.remote, isOn: Binding { state.remote } set: { actions.setRemote($0) }).labelsHidden().tint(Tint.blue).padding(.trailing, 8)
                    }
                    if state.remote {
                        Setting(title: t.server, detail: state.ownServer.isEmpty ? t.publicServer : state.ownServer) { Link(t.change) { show(.server) }.accessibilityIdentifier("server") }
                    }
                }
                .rows()
                VStack(spacing: 0) {
                    Setting(title: t.version) { value(Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "") }
                    Setting(title: t.privacy) { Link(t.see) { openURL(t.privacyLink) } }
                }
                .rows()
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 14)
        }
    }

    private func value(_ text: String) -> some View { Words(text, 15, tint: Tint.sub, lines: 1).padding(.trailing, 8).layoutPriority(1) }
}

struct NameSheet: View {
    @State var name: String
    let actions: Actions
    let close: () -> Void

    var body: some View {
        Sheet(close: close) {
            Field(label: t.name, value: $name)
            Buttons(yes: t.save, onNo: close) {
                actions.rename(name)
                close()
            }
        }
    }
}

struct ServerSheet: View {
    let state: AppState
    let actions: Actions
    let close: () -> Void
    @State private var own: Int
    @State private var address: String
    @State private var key = ""
    @State private var keyChanged = false
    @State private var wrong = false

    init(state: AppState, actions: Actions, close: @escaping () -> Void) {
        (self.state, self.actions, self.close) = (state, actions, close)
        _own = .init(initialValue: state.ownServer.isEmpty ? 0 : 1)
        _address = .init(initialValue: state.ownServer)
    }

    var body: some View {
        Sheet(close: close) {
            Words(t.server, 20, bold: true)
            Segments(labels: [t.publicServer, t.ownServer], selected: $own)
            if own == 1 {
                Field(label: t.address, value: $address, hint: "tunnel.example.com").keyboardType(.URL).textInputAutocapitalization(.never).onChange(of: address) { _ in wrong = false }
                if wrong { Words(t.error("server"), 14, tint: Tint.bad) }
                Field(label: t.key, value: $key, hint: state.hasKey && !keyChanged ? t.keySaved : t.noKey, secret: true).onChange(of: key) { _ in keyChanged = true }
            }
            Buttons(yes: t.save, onNo: close) {
                let saved = own == 1 ? !address.trimmingCharacters(in: .whitespaces).isEmpty && actions.setServer(address, key: keyChanged ? key : nil) : actions.setServer("", key: "")
                if saved { close() } else { wrong = true }
            }
        }
    }
}
