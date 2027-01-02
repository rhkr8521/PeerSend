const files = "https://github.com/rhkr8521/PeerSend/releases/latest/download";
// Ubuntu 데스크톱에는 curl이 기본으로 들어 있지 않다
const script = (name, fetch = "curl -fsSL") => `sudo bash -c "$(${fetch} https://rhkr8521.github.io/PeerSend/${name})"`;
export const install = script("tunnel.sh");
export const downloads = [
  { os: "windows", name: "Windows", links: [["", `${files}/PeerSend-Setup.exe`]] },
  { os: "macos", name: "macOS", links: [["Apple", `${files}/PeerSend-macos-arm64.dmg`], ["Intel", `${files}/PeerSend-macos-x64.dmg`]] },
  { os: "linux", name: "Linux", links: [["", "/linux"]] },
  // 2.0 앱이 나오면 links에 스토어 주소를 넣는다. 비어 있으면 "준비 중"으로 나온다
  { os: "android", name: "Android", links: [] },
  { os: "ios", name: "iPhone · iPad", links: [] },
];

// 새 글을 맨 위에 넣는다: { date: "2027-01-02", ko: ["제목", "본문"], en: ["Title", "Body"] }
export const notices = [
  {
    date: "2027-01-02",
    ko: ["PeerSend 1.x 지원 종료", "1.x의 지원이 끝났습니다. 1.x는 2.0과 연결되지 않으니 Windows, macOS, Linux에서는 2.0을 새로 설치하세요. Android와 iPhone용 2.0은 준비 중입니다."],
    en: ["PeerSend 1.x is no longer supported", "Support for 1.x has ended. It cannot connect to 2.0, so please install 2.0 on Windows, macOS and Linux. The 2.0 apps for Android and iPhone are on the way."],
  },
];

export const licenses = [
  [{ ko: "PC 프로그램", en: "Desktop program" }, [
    ["Python", "PSF-2.0", "https://www.python.org/"],
    ["FastAPI", "MIT", "https://github.com/fastapi/fastapi"],
    ["Uvicorn", "BSD-3-Clause", "https://github.com/Kludex/uvicorn"],
    ["aiohttp", "Apache-2.0 · MIT", "https://github.com/aio-libs/aiohttp"],
    ["websockets", "BSD-3-Clause", "https://github.com/python-websockets/websockets"],
    ["psutil", "BSD-3-Clause", "https://github.com/giampaolo/psutil"],
    ["python-zeroconf", "LGPL-2.1", "https://github.com/python-zeroconf/python-zeroconf"],
    ["cryptography", "Apache-2.0 · BSD-3-Clause", "https://github.com/pyca/cryptography"],
    ["keyring", "MIT", "https://github.com/jaraco/keyring"],
    ["certifi", "MPL-2.0", "https://github.com/certifi/python-certifi"],
    ["Microsoft WebView2 SDK", "BSD-3-Clause", "https://www.nuget.org/packages/Microsoft.Web.WebView2"],
    ["PyObjC", "MIT", "https://github.com/ronaldoussoren/pyobjc"],
    ["PyInstaller", "GPL-2.0 (bootloader exception)", "https://github.com/pyinstaller/pyinstaller"],
    ["React", "MIT", "https://github.com/facebook/react"],
  ]],
  ["Android", [
    ["AndroidX, Jetpack Compose", "Apache-2.0", "https://developer.android.com/jetpack/androidx"],
    ["Kotlin, kotlinx.coroutines", "Apache-2.0", "https://kotlinlang.org/"],
    ["OkHttp, Okio", "Apache-2.0", "https://square.github.io/okhttp/"],
  ]],
  [{ ko: "터널 서버", en: "Tunnel server" }, [
    ["Go, golang.org/x", "BSD-3-Clause", "https://go.dev/"],
    ["coder/websocket", "ISC", "https://github.com/coder/websocket"],
  ]],
  [{ ko: "홈페이지", en: "Homepage" }, [
    ["Android 로봇 (Google) · Android robot", "CC BY 3.0", "https://developer.android.com/distribute/marketing-tools/brand-guidelines"],
  ]],
];

export const text = {
  ko: {
    title: "PeerSend - 파일을 기기에서 기기로 바로", description: "기기와 기기 사이에서 사진, 영상, 문서를 클라우드에 올리지 않고 보냅니다.",
    download: "다운로드", tunnel: "터널 서버", notice: "공지사항", menu: "메뉴", other: "English", home: "홈",
    hero: ["파일을 기기에서", "기기로 바로"], lead: ["기기와 기기 사이에서 사진, 영상, 문서를", "클라우드에 올리지 않고 보냅니다."],
    getFor: "{}용 받기", others: "다른 기기용", picture: "서재 PC에서 내 휴대폰으로 사진을 보내는 그림",
    pc: "서재 PC", photos: "여행 사진 24장", phone: "내 휴대폰", receiving: "받는 중", file: "사진.zip",
    how: "가까워도, 멀리 있어도", near: ["같은 Wi-Fi에서는 자동으로", "주변 기기가 목록에 나옵니다. 고르고 보내면 끝입니다."],
    far: ["다른 곳에서는 연결 코드로", "상대 기기의 여섯 자리 코드를 넣으면 연결됩니다."],
    safe: ["보내는 기기에서 잠그고, 받는 기기에서 엽니다", "터널 서버는 암호화된 데이터를 전달만 하고 저장하지 않습니다."],
    needs: { windows: "10 이상", macos: "Apple 칩 · Intel", linux: "Ubuntu · Debian", android: "10 이상", ios: "iOS 16 이상" }, get: "받기", chips: { Apple: "Apple 칩", Intel: "Intel" }, soon: "2.0 준비 중",
    own: ["내 터널 서버 만들기", "Ubuntu, Debian 서버에 명령 한 줄로 설치합니다."], guide: "설치 방법", copy: "복사", copied: "복사됨",
    up: "공개 터널 정상", down: "공개 터널 연결 안 됨", status: "서버 상태",
    live: {
      title: "공개 터널 상태", relayDown: "파일 중계 장애", unknown: "상태 확인 안 됨", checking: "확인 중", nearby: "같은 Wi-Fi에 있는 기기끼리는 지금도 보낼 수 있습니다.",
      sender: "보내는 기기", tunnel: "공개 터널", receiver: "받는 기기", silent: "응답 없음", failing: "중계 안 됨",
      days: "최근 90일", server: "서버 연결", relay: "파일 중계", good: "정상", part: "일부 장애", bad: "연결 안 됨", none: "기록 없음", today: "오늘",
      speed: "응답 속도", day: "최근 24시간", ago24: "24시간 전", ago12: "12시간 전", now: "지금", uptime: "가동률", spans: { 1: "24시간", 7: "7일", 30: "30일", 90: "90일" }, since: "{}부터 기록",
      events: "장애 기록", noEvents: "장애 기록이 없습니다", serverEvent: "서버에 연결할 수 없음", relayEvent: "파일 중계 실패", open: "진행 중", closed: "해결됨",
      justNow: "방금 확인", checked: "{} 전 확인", from: "{}부터", lasting: "{}째", minutes: "{}분", hours: "{}시간", dayCount: "{}일", zone: "",
    },
    privacy: "개인정보처리방침", terms: "이용약관", licenses: "오픈소스 라이선스",
    noNotice: "공지사항이 없습니다", missing: "페이지를 찾을 수 없습니다", goHome: "홈으로",
    steps: [
      ["준비", ["Ubuntu 20.04 이상이나 Debian 11 이상 서버 (64비트 x86, ARM)", "DNS의 A 레코드가 이 서버를 가리키는 주소. 예: tunnel.example.com", "방화벽에서 TCP 443 열기. 클라우드 서버라면 업체 화면에서도 여세요."]],
      ["설치", ["서버에서 실행합니다."], install],
      ["질문 세 가지에 답하기", ["서버 주소: 준비한 주소를 넣습니다. HTTPS 인증서는 자동으로 받습니다.", "접속 키: 켜면 키가 있는 사람만 쓸 수 있습니다. 키는 설치가 끝날 때 나옵니다.", "방화벽: 서버의 방화벽(ufw)이 켜져 있으면 443 포트를 열지 묻습니다."]],
      ["앱에 연결", ["설정 > 터널 서버에서 직접 설치한 서버를 고르고 주소와 접속 키를 넣습니다. 보내는 기기와 받는 기기 모두 같은 서버를 써야 합니다."]],
    ],
    manage: "관리", commands: [["상태 보기", "sudo peersend-tunnel status"], ["접속 키 보기", "sudo peersend-tunnel key"], ["설정 바꾸기", "sudo dpkg-reconfigure peersend-tunnel"], ["업데이트", "sudo apt update && sudo apt install peersend-tunnel"], ["로그 보기", "sudo journalctl -u peersend-tunnel -f"], ["설정까지 삭제", "sudo apt purge peersend-tunnel"]],
    linux: "Linux에 설치하기",
    linuxSteps: [
      ["준비", ["Ubuntu 22.04 이상이나 Debian 12 이상 (64비트 x86, ARM)"]],
      ["설치", ["터미널에서 실행합니다."], script("install.sh", "wget -qO-")],
      ["열기", ["프로그램 목록에서 PeerSend를 누릅니다."]],
    ],
    linuxCommands: [["업데이트", "sudo apt update && sudo apt install peersend"], ["방화벽(ufw) 열기", "sudo ufw allow PeerSend"], ["삭제", "sudo apt remove peersend"]],
  },
  en: {
    title: "PeerSend - Files straight from device to device", description: "Send photos, videos and documents between any of your devices without uploading them to a cloud.",
    download: "Download", tunnel: "Tunnel server", notice: "Notices", menu: "Menu", other: "한국어", home: "Home",
    hero: ["Files, straight from", "device to device"], lead: ["Send photos, videos and documents between", "any of your devices, without a cloud."],
    getFor: "Get it for {}", others: "Other devices", picture: "A computer sending photos to a phone",
    pc: "Study PC", photos: "24 travel photos", phone: "My phone", receiving: "Receiving", file: "photos.zip",
    how: "Near or far", near: ["Automatic on the same Wi-Fi", "Nearby devices show up in the list. Pick one and send."],
    far: ["A code from anywhere else", "Enter the six-digit code of the other device to connect."],
    safe: ["Locked on the sender, opened on the receiver", "The tunnel server only passes encrypted data along. It does not store it."],
    needs: { windows: "10 or later", macos: "Apple silicon · Intel", linux: "Ubuntu · Debian", android: "10 or later", ios: "iOS 16 or later" }, get: "Download", chips: { Apple: "Apple silicon", Intel: "Intel" }, soon: "2.0 coming soon",
    own: ["Run your own tunnel server", "One command on an Ubuntu or Debian server."], guide: "How to install", copy: "Copy", copied: "Copied",
    up: "Public tunnel is up", down: "Public tunnel not reachable", status: "Server status",
    live: {
      title: "Public tunnel status", relayDown: "Files are not getting through", unknown: "Status unknown", checking: "Checking", nearby: "Devices on the same Wi-Fi can still send to each other.",
      sender: "Sender", tunnel: "Public tunnel", receiver: "Receiver", silent: "No answer", failing: "Not relaying",
      days: "Last 90 days", server: "Server connection", relay: "File relay", good: "Working", part: "Partial outage", bad: "Not reachable", none: "No data", today: "Today",
      speed: "Response time", day: "Last 24 hours", ago24: "24 hours ago", ago12: "12 hours ago", now: "Now", uptime: "Uptime", spans: { 1: "24 hours", 7: "7 days", 30: "30 days", 90: "90 days" }, since: "Since {}",
      events: "Incidents", noEvents: "There are no incidents", serverEvent: "Server not reachable", relayEvent: "File relay failed", open: "Ongoing", closed: "Resolved",
      justNow: "Checked just now", checked: "Checked {} ago", from: "Since {}", lasting: "{} so far", minutes: "{} min", hours: "{} hr", dayCount: "{} d", zone: " KST",
    },
    privacy: "Privacy Policy", terms: "Terms of Service", licenses: "Open-source licenses",
    noNotice: "There are no notices", missing: "Page not found", goHome: "Go home",
    steps: [
      ["Before you start", ["A server with Ubuntu 20.04 or later, or Debian 11 or later (64-bit x86 or ARM)", "An address whose DNS A record points to the server, such as tunnel.example.com", "TCP 443 open in the firewall, including your provider's own firewall"]],
      ["Install", ["Run this on the server."], install],
      ["Answer three questions", ["Address: enter the one you prepared. The HTTPS certificate is issued automatically.", "Access key: when on, only people with the key can use the server. The key is shown when the installation ends.", "Firewall: if ufw is on, you are asked whether to open port 443."]],
      ["Connect the apps", ["In Settings > Tunnel server, choose My own server and enter the address and the access key. Both devices must use the same server."]],
    ],
    manage: "Manage", commands: [["Status", "sudo peersend-tunnel status"], ["Show the access key", "sudo peersend-tunnel key"], ["Change the settings", "sudo dpkg-reconfigure peersend-tunnel"], ["Update", "sudo apt update && sudo apt install peersend-tunnel"], ["Logs", "sudo journalctl -u peersend-tunnel -f"], ["Remove with its settings", "sudo apt purge peersend-tunnel"]],
    linux: "Install on Linux",
    linuxSteps: [
      ["Before you start", ["Ubuntu 22.04 or later, or Debian 12 or later (64-bit x86 or ARM)"]],
      ["Install", ["Run this in a terminal."], script("install.sh", "wget -qO-")],
      ["Open", ["Open PeerSend from your applications."]],
    ],
    linuxCommands: [["Update", "sudo apt update && sudo apt install peersend"], ["Open the firewall (ufw)", "sudo ufw allow PeerSend"], ["Remove", "sudo apt remove peersend"]],
  },
};
