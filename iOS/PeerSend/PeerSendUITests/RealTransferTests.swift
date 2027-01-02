import XCTest

/// 앱을 눌러 보며 PC와 주고받는다. tests/ios_device.py가 PC 쪽을 맡아 실행한다.
final class RealTransferTests: XCTestCase {
    private let app = XCUIApplication()
    private let environment = ProcessInfo.processInfo.environment

    private func tell(_ message: String) throws {
        let file = try XCTUnwrap(FileHandle(forWritingAtPath: environment["PEERSEND_TALK"]!))
        file.seekToEndOfFile()
        file.write(Data("\(message)\n".utf8))
        try file.close()
    }

    private func wait(_ element: XCUIElement, _ limit: Double = 40, line: UInt = #line) throws {
        if !element.waitForExistence(timeout: limit) {
            add(XCTAttachment(screenshot: app.screenshot()))
            XCTFail("no \(element)\n\(app.debugDescription)", line: line)
            throw XCTSkip()
        }
    }

    private func press(_ name: String, line: UInt = #line) throws {
        let button = app.buttons[name].firstMatch
        try wait(button, line: line)
        for _ in 0..<40 where !button.isEnabled { Thread.sleep(forTimeInterval: 0.5) } // 사진을 추가하는 동안에는 보낼 수 없다
        button.tap()
    }

    private func pickPhotos(_ count: Int) throws {
        try press("사진·동영상")
        let photos = app.scrollViews.otherElements.images.matching(NSPredicate(format: "label CONTAINS[c] '사진' OR label CONTAINS[c] 'photo'"))
        try wait(photos.firstMatch)
        for at in 0..<count { photos.element(boundBy: at).coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap() } // 다른 프로세스의 창이라 tap()은 누르지 못한다
        let add = app.buttons.matching(NSPredicate(format: "label IN {'추가', 'Add', '완료', 'Done'}")).firstMatch
        try wait(add)
        add.tap()
        try wait(app.buttons["바꾸기"])
    }

    func testExchangesFilesWithTheComputer() throws {
        continueAfterFailure = false
        let server = try XCTUnwrap(environment["PEERSEND_SERVER"]), code = try XCTUnwrap(environment["PEERSEND_CODE"])
        app.launchArguments = ["-AppleLanguages", "(ko)", "-AppleLocale", "ko_KR"]
        app.launch()

        try press("tab2")
        try press("server")
        try press("직접 설치한 서버")
        let address = app.textFields["서버 주소"]
        try wait(address)
        address.tap()
        address.typeText(server)
        try press("저장")
        try press("tab0")
        try press("멀리 있는 기기")
        try wait(app.staticTexts["code"])
        try tell("code \(app.staticTexts["code"].label.filter(\.isNumber))")

        for way in ["tunnel", "direct"] { // PC가 터널로 한 번, 바로 한 번 보낸다
            try wait(app.buttons["받기"])
            try tell("request")
            try press("받기")
            try press("보기")
            try wait(app.buttons.matching(NSPredicate(format: "label CONTAINS 'from-computer'")).firstMatch)
            try press("tab0") // 알리고 나면 다음 요청이 와서 화면을 가린다
            try tell("saved \(way)")
        }

        try pickPhotos(2)
        let field = app.textFields["peerCode"]
        try wait(field)
        field.tap()
        field.typeText(code)
        try press("연결")
        try wait(app.staticTexts["시험 PC로 2개 보냈습니다"], 90)
        try tell("sent")

        // 같은 네트워크의 기기가 목록에 나타나고, 골라서 보낼 수 있다
        try press("닫기")
        try press("가까운 기기")
        let near = app.buttons.matching(NSPredicate(format: "label CONTAINS '시험 PC'")).firstMatch
        try wait(near, 60)
        near.tap()
        try pickPhotos(1)
        try press("시험 PC로 보내기")
        try wait(app.staticTexts["시험 PC로 1개 보냈습니다"], 90)
        try tell("sent nearby")
    }
}
