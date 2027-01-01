// swift-tools-version:5.9
// 통신 부분만 Mac에서 시험한다: swift test --package-path iOS. 앱은 PeerSend.xcodeproj로 만든다.
import PackageDescription

let package = Package(
    name: "PeerSendCore",
    platforms: [.macOS(.v13), .iOS(.v16)],
    targets: [
        .target(name: "PeerSendCore", path: "PeerSend/PeerSend/Core"),
        .testTarget(name: "PeerSendCoreTests", dependencies: ["PeerSendCore"], path: "CoreTests"),
    ]
)
