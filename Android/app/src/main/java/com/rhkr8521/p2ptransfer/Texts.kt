package com.rhkr8521.p2ptransfer

import java.util.Locale

// PC와 iPhone의 문장과 같다 (web/src/text.js)

/** "PC로", "휴대폰으로"처럼 앞 글자에 맞춘다. */
fun toward(name: String): String {
    val last = name.trim().lastOrNull() ?: return "로"
    return when {
        last in '가'..'힣' -> if ((last - '가') % 28 in listOf(0, 8)) "로" else "으로"
        last.isDigit() -> if (last in "036") "으로" else "로"
        else -> if (Regex("(phone|[mn])$", RegexOption.IGNORE_CASE).containsMatchIn(name.trim())) "으로" else "로"
    }
}

private fun plural(n: Int, word: String) = if (n == 1) "$n $word" else "$n ${word}s"

class Texts(private val ko: Boolean) {
    val locale: Locale = if (ko) Locale.KOREAN else Locale.ENGLISH
    private fun of(korean: String, english: String) = if (ko) korean else english

    val send = of("보내기", "Send")
    val received = of("받은 파일", "Received")
    val settings = of("설정", "Settings")

    val nearby = of("가까운 기기", "Nearby")
    val far = of("멀리 있는 기기", "Far away")
    val noPeers = of("가까운 기기가 없습니다", "No devices nearby")
    val refresh = of("다시 찾기", "Search again")
    val myCode = of("내 연결 코드", "My code")
    val peerCode = of("상대 코드 입력", "Code on the other device")
    val connect = of("연결", "Connect")
    val off = of("멀리 있는 기기와 연결이 꺼져 있습니다", "Connecting to devices far away is off")
    val turnOn = of("켜기", "Turn on")
    val on = of("켜짐", "On")
    val connectingServer = of("터널 서버에 연결하는 중", "Connecting to the tunnel server")

    val files = of("보낼 파일", "Files to send")
    val photosAndVideos = of("사진·동영상", "Photos & videos")
    val otherFiles = of("파일", "Files")
    val addFiles = of("파일을 추가하세요", "Add files")
    val adding = of("추가하는 중", "Adding")
    val change = of("바꾸기", "Change")
    val clear = of("비우기", "Clear")
    val done = of("완료", "Done")
    fun remove(name: String) = of("$name 빼기", "Remove $name")
    fun count(n: Int) = of("${n}개", plural(n, "file"))
    fun photos(n: Int) = of("사진 ${n}장", plural(n, "photo"))
    fun sendTo(name: String) = of("$name${toward(name)} 보내기", "Send to $name")
    val pickPeer = of("받을 기기를 고르세요", "Choose a device")

    fun incoming(name: String) = of("${name}에서 보냅니다", "$name is sending you files")
    fun andMore(name: String, n: Int) = if (n > 1) of("$name 외 ${n - 1}개", "$name and ${n - 1} more") else name
    val pin = of("확인 번호", "Confirmation number")
    val reject = of("거절", "Decline")
    val accept = of("받기", "Accept")

    val connecting = of("연결하는 중", "Connecting")
    val waiting = of("상대가 받기를 누르면 시작합니다", "Starts when the other device accepts")
    val saving = of("마무리하는 중", "Finishing")
    fun sendingTo(name: String) = of("$name${toward(name)} 보내는 중", "Sending to $name")
    fun receivingFrom(name: String) = of("${name}에서 받는 중", "Receiving from $name")
    fun position(file: String, index: Int, total: Int) = of("$file · ${total}개 중 ${index}번째", "$file · $index of $total")
    fun perSecond(size: String) = of("초당 $size", "$size/s")
    fun left(time: String) = of("$time 남음", "$time left")
    val stop = of("중단", "Stop")
    fun sent(name: String, n: Int) = of("$name${toward(name)} ${n}개 보냈습니다", "Sent ${plural(n, "file")} to $name")
    fun receivedFrom(name: String, n: Int) = of("${name}에서 ${n}개 받았습니다", "Received ${plural(n, "file")} from $name")
    fun partly(n: Int) = of("${n}개는 저장했습니다", "${plural(n, "file")} saved")
    val see = of("보기", "View")
    val close = of("닫기", "Close")

    val select = of("선택", "Select")
    val all = of("전체", "All")
    val photo = of("사진", "Photos")
    val document = of("문서", "Documents")
    val nothing = of("받은 파일이 없습니다", "No files yet")
    val today = of("오늘", "Today")
    val yesterday = of("어제", "Yesterday")
    val share = of("공유", "Share")
    val delete = of("삭제", "Delete")
    fun deleteAll(n: Int) = of("${n}개를 이 기기에서 지울까요?", "Delete ${plural(n, "file")} from this device?")
    val cannotOpen = of("이 파일을 열 수 있는 앱이 없습니다", "No app can open this file")

    val name = of("이 기기의 이름", "Name of this device")
    val folder = of("저장 폴더", "Save to")
    val notify = of("파일이 오면 알림", "Notify me about incoming files")
    val remote = of("멀리 있는 기기와 연결", "Connect to devices far away")
    val server = of("터널 서버", "Tunnel server")
    val publicServer = of("공개 서버", "Public server")
    val ownServer = of("직접 설치한 서버", "My own server")
    val address = of("서버 주소", "Server address")
    val key = of("접속 키", "Access key")
    val keySaved = of("저장됨", "Saved")
    val noKey = of("없으면 비워 두세요", "Leave empty if there is none")
    val cancel = of("취소", "Cancel")
    val save = of("저장", "Save")
    val licenses = of("오픈소스 라이선스", "Open source licenses")
    val privacy = of("개인정보처리방침", "Privacy policy")
    val privacyLink = of("https://www.peersend.kro.kr/privacy?lang=ko", "https://www.peersend.kro.kr/privacy?lang=en")
    val version = of("버전", "Version")
    val newVersion = of("새 버전이 있습니다", "A new version is available")
    val update = of("업데이트", "Update")
    val channelRequests = of("받기 요청", "Incoming files")
    val channelTransfers = of("전송 상태", "Transfers")

    fun remoteError(reason: String) = when (reason) {
        "denied" -> of("접속 키가 맞지 않습니다", "The access key is wrong")
        "too_many" -> of("너무 많이 시도했습니다. 잠시 뒤 다시 연결합니다", "Too many tries. Reconnecting soon")
        "full" -> of("터널 서버가 가득 찼습니다", "The tunnel server is full")
        else -> connectingServer
    }

    fun error(reason: String) = when (reason) {
        "declined" -> of("상대가 거절했습니다", "The other device declined")
        "busy" -> of("상대가 다른 파일을 주고받는 중입니다", "The other device is busy")
        "space" -> of("저장할 공간이 부족합니다", "Not enough space")
        "timeout" -> of("상대가 답하지 않았습니다", "No answer from the other device")
        "cancelled" -> of("중단했습니다", "Stopped")
        "cancelled_by_peer" -> of("상대가 중단했습니다", "The other device stopped")
        "lost" -> of("연결이 끊겼습니다", "The connection was lost")
        "connect" -> of("기기에 연결하지 못했습니다", "Could not connect to the device")
        "version" -> of("상대의 PeerSend를 업데이트해야 합니다", "PeerSend on the other device needs an update")
        "file" -> of("파일을 읽지 못했습니다", "Could not read the file")
        "disk" -> of("파일을 저장하지 못했습니다", "Could not save the file")
        "files" -> of("파일은 한 번에 1000개까지 보낼 수 있습니다", "You can send up to 1000 files at once")
        "not_found" -> of("코드가 맞지 않거나 상대 기기가 꺼져 있습니다", "The code is wrong or the other device is off")
        "own_code" -> of("이 기기의 코드입니다", "That is the code of this device")
        "too_many" -> of("너무 많이 시도했습니다. 10분 뒤 다시 하세요", "Too many tries. Try again in 10 minutes")
        "denied" -> of("접속 키가 맞지 않습니다", "The access key is wrong")
        "full" -> of("터널 서버가 가득 찼습니다", "The tunnel server is full")
        "server" -> of("서버 주소가 올바르지 않습니다", "That is not a valid server address")
        else -> of("문제가 생겼습니다", "Something went wrong")
    }

    fun size(bytes: Long): String {
        var value = bytes.toDouble()
        var unit = 0
        while (value >= 1000 && unit < 4) {
            value /= 1000
            unit++
        }
        val number = if (unit > 0 && value < 100) "%.1f".format(Locale.ROOT, value).removeSuffix(".0") else "%.0f".format(Locale.ROOT, value)
        return "$number ${listOf("B", "KB", "MB", "GB", "TB")[unit]}"
    }

    fun duration(seconds: Long): String {
        val minutes = (seconds + 30) / 60
        return when {
            seconds < 60 -> maxOf(1, seconds).let { of("${it}초", "${it}s") }
            minutes < 60 -> of("${minutes}분", "$minutes min")
            else -> of("${minutes / 60}시간 ${minutes % 60}분", "${minutes / 60} h ${minutes % 60} min")
        }
    }

    companion object {
        fun current() = Texts(Locale.getDefault().language == "ko")
        val systems = mapOf("windows" to "Windows", "macos" to "macOS", "linux" to "Linux", "android" to "Android", "ios" to "iPhone", "ipados" to "iPad")
    }
}
