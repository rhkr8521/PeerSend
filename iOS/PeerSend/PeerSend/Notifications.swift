import UserNotifications

/// 다른 앱을 보는 동안 온 일을 알린다.
enum Notifications {
    private static let center = UNUserNotificationCenter.current()

    static func allowed() async -> Bool { [.authorized, .provisional].contains(await center.notificationSettings().authorizationStatus) }

    /// 이미 거절했으면 다시 묻지 않고 false
    static func turnOn() async -> Bool { (try? await center.requestAuthorization(options: [.alert, .sound])) ?? false }

    private static func show(_ id: String, _ title: String, _ body: String) {
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        content.sound = .default
        center.add(UNNotificationRequest(identifier: id, content: content, trigger: nil))
    }

    static func ask(_ request: Request) {
        let t = Texts.current
        show("request", t.incoming(request.name), "\(t.andMore(request.files[0].name, request.files.count)) · \(t.size(request.total))")
    }

    static func finished(_ result: Finished) {
        let t = Texts.current
        show("finished", result.error.isEmpty ? (result.sending ? t.sent(result.peer, result.count) : t.receivedFrom(result.peer, result.count)) : t.error(result.error), result.error.isEmpty ? "" : result.peer)
    }

    static func clear(_ ids: [String] = ["request", "finished"]) { center.removeDeliveredNotifications(withIdentifiers: ids) }
}
