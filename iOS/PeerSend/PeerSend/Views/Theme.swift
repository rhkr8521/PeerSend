import SwiftUI
import UIKit

// 색과 아이콘은 PC, Android와 같다 (web/src/styles.css, web/src/icons.jsx)

private func color(_ light: UInt32, _ dark: UInt32) -> Color {
    func parts(_ hex: UInt32) -> UIColor {
        UIColor(red: CGFloat(hex >> 16 & 255) / 255, green: CGFloat(hex >> 8 & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: 1)
    }
    return Color(UIColor { parts($0.userInterfaceStyle == .dark ? dark : light) })
}

enum Tint {
    static let background = color(0xF4F7FB, 0x0D1724)
    static let card = color(0xFFFFFF, 0x152232)
    static let track = color(0xEDF2F8, 0x0D1724)
    static let ink = color(0x10243B, 0xEDF3FA)
    static let sub = color(0x5A6D83, 0x9DB0C5)
    static let line = color(0xD7E0EA, 0x2A3B50)
    static let blue = color(0x17508F, 0x5D9FE6)
    static let blueSoft = color(0xE6EFF9, 0x1B314B)
    static let onBlue = color(0xFFFFFF, 0x08203A)
    static let orange = color(0xE8730C, 0xFF9A47)
    static let orangeSoft = color(0xFDEEE0, 0x3B2A1B)
    static let good = color(0x16794A, 0x5FCF97)
    static let bad = color(0xB3261E, 0xFF9C92)
    static let badSoft = color(0xFBE9E7, 0x42211F)
}

/// 24×24 칸에 그린 선 그림
enum Glyph {
    case pc, phone, file, image, video, send, settings, close, check, alert, download

    static func device(_ os: String) -> Glyph { ["android", "ios", "ipados"].contains(os) ? .phone : .pc }

    var path: Path {
        switch self {
        case .pc: return Path(box(3, 4, 18, 12), "M8 20h8M12 16v4")
        case .phone: return Path(box(7, 2.5, 10, 19, 2.5), "M11 18.5h2")
        case .file: return Path(nil, "M6 3h8l4 4v14H6zM14 3v4h4")
        case .image: return Path(box(3, 4, 18, 16), "M3 16l5 -5 4 4 3 -3 6 6", circle(15.5, 8.5, 1.2))
        case .video: return Path(box(3, 5, 13, 14), "M16 10.5l5 -3v9l-5 -3")
        case .send: return Path(nil, "M4 12l16 -8 -6 16 -3 -6z")
        case .settings: return Path(nil, "M4 7h10M18 7h2M4 17h2M10 17h10", circle(16, 7, 2), circle(8, 17, 2))
        case .close: return Path(nil, "M6 6l12 12M18 6l-12 12")
        case .check: return Path(nil, "M5 12.5l4.5 4.5 9.5 -9.5")
        case .alert: return Path(nil, "M12 7.5v5.5M12 16.5v0.01", circle(12, 12, 9))
        case .download: return Path(nil, "M12 4v11M7.5 11l4.5 4.5 4.5 -4.5M5 20h14")
        }
    }
}

private func box(_ x: CGFloat, _ y: CGFloat, _ width: CGFloat, _ height: CGFloat, _ radius: CGFloat = 2) -> Path {
    Path(roundedRect: CGRect(x: x, y: y, width: width, height: height), cornerRadius: radius)
}

private func circle(_ x: CGFloat, _ y: CGFloat, _ radius: CGFloat) -> Path {
    Path(ellipseIn: CGRect(x: x - radius, y: y - radius, width: radius * 2, height: radius * 2))
}

private extension Path {
    /// SVG의 M, l, h, v, H, z만 안다. 숫자는 빈칸으로 나눈다.
    init(_ first: Path?, _ lines: String, _ rest: Path...) {
        self.init()
        var at = CGPoint.zero
        let scanner = Scanner(string: lines)
        while let command = scanner.scanCharacter() {
            var numbers: [CGFloat] = []
            while let number = scanner.scanDouble() { numbers.append(number) }
            switch command {
            case "M":
                at = CGPoint(x: numbers[0], y: numbers[1])
                move(to: at)
            case "l":
                for pair in stride(from: 0, to: numbers.count, by: 2) {
                    at = CGPoint(x: at.x + numbers[pair], y: at.y + numbers[pair + 1])
                    addLine(to: at)
                }
            case "h", "H", "v":
                if command == "v" { at.y += numbers[0] } else { at.x = numbers[0] + (command == "h" ? at.x : 0) }
                addLine(to: at)
            default: closeSubpath()
            }
        }
        for path in [first].compactMap({ $0 }) + rest { addPath(path) }
    }
}

struct Icon: View {
    let glyph: Glyph
    var size: CGFloat = 24
    var tint = Tint.ink

    init(_ glyph: Glyph, _ size: CGFloat = 24, _ tint: Color = Tint.ink) { (self.glyph, self.size, self.tint) = (glyph, size, tint) }

    var body: some View {
        glyph.path.applying(CGAffineTransform(scaleX: size / 24, y: size / 24))
            .stroke(tint, style: StrokeStyle(lineWidth: 1.8 * size / 24, lineCap: .round, lineJoin: .round))
            .frame(width: size, height: size)
            .accessibilityHidden(true)
    }
}
