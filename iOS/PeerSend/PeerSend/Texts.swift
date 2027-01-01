import Foundation

// PC와 Android의 문장과 같다 (web/src/text.js)

/// "PC로", "휴대폰으로"처럼 앞 글자에 맞춘다.
func toward(_ name: String) -> String {
    let name = name.trimmingCharacters(in: .whitespacesAndNewlines)
    guard let last = name.unicodeScalars.last else { return "로" }
    if (0xAC00...0xD7A3).contains(last.value) { return [0, 8].contains((last.value - 0xAC00) % 28) ? "로" : "으로" }
    if ("0"..."9").contains(last) { return "036".unicodeScalars.contains(last) ? "으로" : "로" }
    return name.range(of: "(phone|[mn])$", options: [.regularExpression, .caseInsensitive]) != nil ? "으로" : "로"
}

private func plural(_ n: Int, _ word: String) -> String { n == 1 ? "\(n) \(word)" : "\(n) \(word)s" }

struct Texts {
    let ko: Bool
    static let current = Texts(ko: Bundle.main.preferredLocalizations.first == "ko")
    static let systems = ["windows": "Windows", "macos": "macOS", "linux": "Linux", "android": "Android", "ios": "iPhone", "ipados": "iPad"]

    var locale: Locale { Locale(identifier: ko ? "ko" : "en") }
    private func of(_ korean: String, _ english: String) -> String { ko ? korean : english }

    var send: String { of("보내기", "Send") }
    var received: String { of("받은 파일", "Received") }
    var settings: String { of("설정", "Settings") }

    var nearby: String { of("가까운 기기", "Nearby") }
    var far: String { of("멀리 있는 기기", "Far away") }
    var noPeers: String { of("가까운 기기가 없습니다", "No devices nearby") }
    var refresh: String { of("다시 찾기", "Search again") }
    var myCode: String { of("내 연결 코드", "My code") }
    var peerCode: String { of("상대 코드 입력", "Code on the other device") }
    var connect: String { of("연결", "Connect") }
    var off: String { of("멀리 있는 기기와 연결이 꺼져 있습니다", "Connecting to devices far away is off") }
    var turnOn: String { of("켜기", "Turn on") }
    var on: String { of("켜짐", "On") }
    var connectingServer: String { of("터널 서버에 연결하는 중", "Connecting to the tunnel server") }

    var files: String { of("보낼 파일", "Files to send") }
    var photosAndVideos: String { of("사진·동영상", "Photos & videos") }
    var otherFiles: String { of("파일", "Files") }
    var addFiles: String { of("파일을 추가하세요", "Add files") }
    var adding: String { of("추가하는 중", "Adding") }
    var change: String { of("바꾸기", "Change") }
    var clear: String { of("비우기", "Clear") }
    var done: String { of("완료", "Done") }
    func remove(_ name: String) -> String { of("\(name) 빼기", "Remove \(name)") }
    func count(_ n: Int) -> String { of("\(n)개", plural(n, "file")) }
    func photos(_ n: Int) -> String { of("사진 \(n)장", plural(n, "photo")) }
    func sendTo(_ name: String) -> String { of("\(name)\(toward(name)) 보내기", "Send to \(name)") }
    var pickPeer: String { of("받을 기기를 고르세요", "Choose a device") }

    func incoming(_ name: String) -> String { of("\(name)에서 보냅니다", "\(name) is sending you files") }
    func andMore(_ name: String, _ n: Int) -> String { n > 1 ? of("\(name) 외 \(n - 1)개", "\(name) and \(n - 1) more") : name }
    var pin: String { of("확인 번호", "Confirmation number") }
    var reject: String { of("거절", "Decline") }
    var accept: String { of("받기", "Accept") }

    var connecting: String { of("연결하는 중", "Connecting") }
    var waiting: String { of("상대가 받기를 누르면 시작합니다", "Starts when the other device accepts") }
    var saving: String { of("마무리하는 중", "Finishing") }
    func sendingTo(_ name: String) -> String { of("\(name)\(toward(name)) 보내는 중", "Sending to \(name)") }
    func receivingFrom(_ name: String) -> String { of("\(name)에서 받는 중", "Receiving from \(name)") }
    func position(_ file: String, _ index: Int, _ total: Int) -> String { of("\(file) · \(total)개 중 \(index)번째", "\(file) · \(index) of \(total)") }
    func perSecond(_ size: String) -> String { of("초당 \(size)", "\(size)/s") }
    func left(_ time: String) -> String { of("\(time) 남음", "\(time) left") }
    var stop: String { of("중단", "Stop") }
    func sent(_ name: String, _ n: Int) -> String { of("\(name)\(toward(name)) \(n)개 보냈습니다", "Sent \(plural(n, "file")) to \(name)") }
    func receivedFrom(_ name: String, _ n: Int) -> String { of("\(name)에서 \(n)개 받았습니다", "Received \(plural(n, "file")) from \(name)") }
    func partly(_ n: Int) -> String { of("\(n)개는 저장했습니다", "\(plural(n, "file")) saved") }
    var see: String { of("보기", "View") }
    var close: String { of("닫기", "Close") }

    var select: String { of("선택", "Select") }
    var all: String { of("전체", "All") }
    var photo: String { of("사진", "Photos") }
    var document: String { of("문서", "Documents") }
    var nothing: String { of("받은 파일이 없습니다", "No files yet") }
    var today: String { of("오늘", "Today") }
    var yesterday: String { of("어제", "Yesterday") }
    var share: String { of("공유", "Share") }
    var delete: String { of("삭제", "Delete") }
    func deleteAll(_ n: Int) -> String { of("\(n)개를 이 기기에서 지울까요?", "Delete \(plural(n, "file")) from this device?") }

    var name: String { of("이 기기의 이름", "Name of this device") }
    var folder: String { of("저장 폴더", "Save to") }
    var notify: String { of("파일이 오면 알림", "Notify me about incoming files") }
    var remote: String { of("멀리 있는 기기와 연결", "Connect to devices far away") }
    var server: String { of("터널 서버", "Tunnel server") }
    var publicServer: String { of("공개 서버", "Public server") }
    var ownServer: String { of("직접 설치한 서버", "My own server") }
    var address: String { of("서버 주소", "Server address") }
    var key: String { of("접속 키", "Access key") }
    var keySaved: String { of("저장됨", "Saved") }
    var noKey: String { of("없으면 비워 두세요", "Leave empty if there is none") }
    var cancel: String { of("취소", "Cancel") }
    var save: String { of("저장", "Save") }
    var version: String { of("버전", "Version") }
    var privacy: String { of("개인정보처리방침", "Privacy policy") }
    var privacyLink: URL { URL(string: of("https://www.peersend.kro.kr/privacy?lang=ko", "https://www.peersend.kro.kr/privacy?lang=en"))! }
    var newVersion: String { of("새 버전이 있습니다", "A new version is available") }
    var update: String { of("업데이트", "Update") }

    func remoteError(_ reason: String) -> String {
        switch reason {
        case "denied": return of("접속 키가 맞지 않습니다", "The access key is wrong")
        case "too_many": return of("너무 많이 시도했습니다. 잠시 뒤 다시 연결합니다", "Too many tries. Reconnecting soon")
        case "full": return of("터널 서버가 가득 찼습니다", "The tunnel server is full")
        default: return connectingServer
        }
    }

    func error(_ reason: String) -> String {
        switch reason {
        case "declined": return of("상대가 거절했습니다", "The other device declined")
        case "busy": return of("상대가 다른 파일을 주고받는 중입니다", "The other device is busy")
        case "space": return of("저장할 공간이 부족합니다", "Not enough space")
        case "timeout": return of("상대가 답하지 않았습니다", "No answer from the other device")
        case "cancelled": return of("중단했습니다", "Stopped")
        case "cancelled_by_peer": return of("상대가 중단했습니다", "The other device stopped")
        case "lost": return of("연결이 끊겼습니다", "The connection was lost")
        case "connect": return of("기기에 연결하지 못했습니다", "Could not connect to the device")
        case "version": return of("상대의 PeerSend를 업데이트해야 합니다", "PeerSend on the other device needs an update")
        case "file": return of("파일을 읽지 못했습니다", "Could not read the file")
        case "disk": return of("파일을 저장하지 못했습니다", "Could not save the file")
        case "files": return of("파일은 한 번에 1000개까지 보낼 수 있습니다", "You can send up to 1000 files at once")
        case "not_found": return of("코드가 맞지 않거나 상대 기기가 꺼져 있습니다", "The code is wrong or the other device is off")
        case "own_code": return of("이 기기의 코드입니다", "That is the code of this device")
        case "too_many": return of("너무 많이 시도했습니다. 10분 뒤 다시 하세요", "Too many tries. Try again in 10 minutes")
        case "denied": return of("접속 키가 맞지 않습니다", "The access key is wrong")
        case "full": return of("터널 서버가 가득 찼습니다", "The tunnel server is full")
        case "server": return of("서버 주소가 올바르지 않습니다", "That is not a valid server address")
        default: return of("문제가 생겼습니다", "Something went wrong")
        }
    }

    var networkOff: String { of("로컬 네트워크를 허용해야 기기를 찾습니다", "Allow local network access to find devices") }
    var openSettings: String { of("설정 열기", "Open Settings") }

    func size(_ bytes: Int64) -> String {
        var value = Double(bytes), unit = 0
        while value >= 1000, unit < 4 {
            value /= 1000
            unit += 1
        }
        var number = String(format: unit > 0 && value < 100 ? "%.1f" : "%.0f", value)
        if number.hasSuffix(".0") { number.removeLast(2) }
        return "\(number) \(["B", "KB", "MB", "GB", "TB"][unit])"
    }

    func duration(_ seconds: Int64) -> String {
        let minutes = (seconds + 30) / 60, short = max(1, seconds)
        if seconds < 60 { return of("\(short)초", "\(short)s") }
        if minutes < 60 { return of("\(minutes)분", "\(minutes) min") }
        return of("\(minutes / 60)시간 \(minutes % 60)분", "\(minutes / 60) h \(minutes % 60) min")
    }
}
