import SwiftUI

let t = Texts.current

struct Words: View {
    let text: String
    var size: CGFloat = 16
    var bold = false
    var tint = Tint.ink
    var lines: Int?
    var align = TextAlignment.leading
    @ScaledMetric private var scale: CGFloat = 1

    init(_ text: String, _ size: CGFloat = 16, bold: Bool = false, tint: Color = Tint.ink, lines: Int? = nil, align: TextAlignment = .leading) {
        (self.text, self.size, self.bold, self.tint, self.lines, self.align) = (text, size, bold, tint, lines, align)
    }

    var body: some View {
        Text(verbatim: text).font(.system(size: size * scale, weight: bold ? .bold : .regular)).foregroundColor(tint).lineLimit(lines).multilineTextAlignment(align)
    }
}

struct Title<Trailing: View>: View {
    let text: String
    @ViewBuilder var trailing: Trailing

    var body: some View {
        HStack(spacing: 16) {
            Words(text, 28, bold: true, lines: 1).accessibilityAddTraits(.isHeader)
            Spacer(minLength: 0)
            trailing
        }
        .frame(minHeight: 48)
    }
}

extension View {
    /// 테두리가 있는 칸
    func bordered(_ fill: Color = Tint.card, _ line: Color = Tint.line, width: CGFloat = 1, radius: CGFloat = 14) -> some View {
        background(fill, in: RoundedRectangle(cornerRadius: radius, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: radius, style: .continuous).strokeBorder(line, lineWidth: width))
    }

    func card(_ padding: CGFloat = 16) -> some View { self.padding(padding).frame(maxWidth: .infinity, alignment: .leading).bordered() }

    /// 설정처럼 줄이 여럿인 칸
    func rows() -> some View { padding(EdgeInsets(top: 4, leading: 16, bottom: 4, trailing: 10)).bordered() }
}

/// 두 줄 글
struct Labels: View {
    let title: String
    var detail: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Words(title, bold: true, lines: 1)
            if let detail, !detail.isEmpty { Words(detail, 14, tint: Tint.sub, lines: 1) }
        }
        .truncationMode(.tail)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct Badge: View {
    let glyph: Glyph
    var orange = false

    var body: some View {
        Icon(glyph, 22, orange ? Tint.orange : Tint.blue)
            .frame(width: 44, height: 44)
            .background(orange ? Tint.orangeSoft : Tint.blueSoft, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
    }
}

struct Action: View {
    enum Look { case main, plain, danger }

    let text: String
    var look = Look.main
    var wide = false
    let action: () -> Void

    init(_ text: String, look: Look = .main, wide: Bool = false, action: @escaping () -> Void) {
        (self.text, self.look, self.wide, self.action) = (text, look, wide, action)
    }

    private struct Style: ButtonStyle {
        let look: Look
        let wide: Bool
        @Environment(\.isEnabled) private var enabled

        func makeBody(configuration: Configuration) -> some View {
            let fill = look == .plain ? Tint.card : !enabled ? Tint.line : look == .main ? Tint.blue : Tint.badSoft
            configuration.label
                .padding(.horizontal, 22)
                .frame(maxWidth: wide ? .infinity : nil, minHeight: wide ? 54 : 48)
                .bordered(fill, look == .plain ? Tint.line : .clear, radius: 12)
                .contentShape(Rectangle())
                .opacity(configuration.isPressed ? 0.7 : 1)
        }
    }

    private struct Label: View {
        let text: String
        let look: Look
        @Environment(\.isEnabled) private var enabled
        var body: some View { Words(text, bold: true, tint: !enabled ? Tint.sub : look == .main ? Tint.onBlue : look == .danger ? Tint.bad : Tint.ink, lines: 1) }
    }

    var body: some View {
        Button(action: action) { Label(text: text, look: look) }.buttonStyle(Style(look: look, wide: wide))
    }
}

/// 글자만 있는 버튼
struct Link: View {
    let text: String
    var tint = Tint.blue
    let action: () -> Void

    init(_ text: String, tint: Color = Tint.blue, action: @escaping () -> Void) { (self.text, self.tint, self.action) = (text, tint, action) }

    var body: some View {
        Button(action: action) {
            Words(text, 15, bold: true, tint: tint, lines: 1).padding(.horizontal, 8).frame(minHeight: 44).contentShape(Rectangle())
        }
        .layoutPriority(1)
    }
}

struct CloseButton: View {
    var label = t.close
    let action: () -> Void

    var body: some View {
        Button(action: action) { Icon(.close, 21, Tint.sub).frame(width: 44, height: 44).contentShape(Rectangle()) }.accessibilityLabel(label)
    }
}

struct Segments: View {
    let labels: [String]
    @Binding var selected: Int

    var body: some View {
        HStack(spacing: 0) {
            ForEach(Array(labels.enumerated()), id: \.offset) { at, label in
                Button { selected = at } label: {
                    Words(label, 15, bold: true, tint: at == selected ? Tint.blue : Tint.sub, lines: 1)
                        .padding(.horizontal, 6)
                        .frame(maxWidth: .infinity, minHeight: 40)
                        .background(at == selected ? Tint.card : .clear, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(at == selected ? .isSelected : [])
            }
        }
        .padding(5)
        .bordered(Tint.track)
    }
}

/// 목록이 비었을 때. 가로세로 가운데에 온다.
struct Empty<Extra: View>: View {
    let text: String
    @ViewBuilder var extra: Extra

    var body: some View {
        VStack(spacing: 4) {
            Words(text, 15, tint: Tint.sub, align: .center)
            extra
        }
        .padding(24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .bordered()
    }
}

struct Field: View {
    let label: String
    @Binding var value: String
    var hint = ""
    var secret = false
    @ScaledMetric private var size: CGFloat = 16
    @FocusState private var focused: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Words(label, 14, tint: Tint.sub).accessibilityHidden(true)
            Group {
                let prompt = Text(verbatim: hint).foregroundColor(Tint.sub)
                if secret { SecureField(label, text: $value, prompt: prompt) } else { TextField(label, text: $value, prompt: prompt) }
            }
            .focused($focused)
            .accessibilityLabel(label)
            .font(.system(size: size))
            .foregroundColor(Tint.ink)
            .tint(Tint.blue)
            .autocorrectionDisabled()
            .padding(.horizontal, 14)
            .frame(minHeight: 50)
            .bordered(Tint.background, focused ? Tint.blue : Tint.line, width: focused ? 2 : 1, radius: 12)
            .contentShape(Rectangle())
            .onTapGesture { focused = true }
        }
    }
}

/// 아래에서 올라오는 창
struct Sheet<Content: View>: View {
    var edge = Color.clear
    var close: (() -> Void)?
    @ViewBuilder var content: Content
    @State private var shown = false

    var body: some View {
        ZStack(alignment: .bottom) {
            Color.black.opacity(0.55).ignoresSafeArea().onTapGesture { close?() }.accessibilityHidden(true)
            let inside = VStack(alignment: .leading, spacing: 16) { content }.padding(22).frame(maxWidth: 560)
            ViewThatFits(in: .vertical) {
                inside
                ScrollView { inside }
            }
            .background(alignment: .top) {
                let shape = UnevenRoundedRectangle(topLeadingRadius: 24, topTrailingRadius: 24, style: .continuous)
                shape.fill(edge).ignoresSafeArea(edges: .bottom)
                shape.fill(Tint.card).padding(.top, edge == .clear ? 0 : 4).ignoresSafeArea(edges: .bottom)
            }
            .offset(y: shown ? 0 : 80)
        }
        .opacity(shown ? 1 : 0)
        .accessibilityElement(children: .contain)
        .accessibilityAddTraits(.isModal)
        .onAppear { withAnimation(.easeOut(duration: 0.2)) { shown = true } }
    }
}

/// 오른쪽에 모은 취소와 확인
struct Buttons: View {
    let yes: String
    var look = Action.Look.main
    let onNo: () -> Void
    let onYes: () -> Void

    var body: some View {
        HStack(spacing: 10) {
            Spacer()
            Action(t.cancel, look: .plain, action: onNo)
            Action(yes, look: look, action: onYes)
        }
    }
}
