// "PC로", "휴대폰으로"처럼 앞 글자에 맞춘다
function toward(name) {
  const last = name.trim().slice(-1);
  const code = last.charCodeAt(0) - 0xac00;
  if (code >= 0 && code < 11172) return [0, 8].includes(code % 28) ? "로" : "으로";
  if (/\d/.test(last)) return "036".includes(last) ? "으로" : "로";
  return /(phone|[mn])$/i.test(name.trim()) ? "으로" : "로";
}

const ko = {
  nearby: "가까운 기기", far: "멀리 있는 기기", found: (n) => `${n}대 찾음`, searching: "찾는 중", refresh: "다시 찾기",
  noPeers: "가까운 기기가 없습니다", peerCode: "상대 기기의 연결 코드", myCode: "내 연결 코드", copy: "복사", copied: "복사됨",
  files: "보낼 파일", count: (n) => `${n}개`, drop: "파일을 끌어 놓거나 눌러서 고르세요", dropNow: "여기에 놓으세요", adding: (n) => `${n}개 추가하는 중`, clear: "비우기", remove: (name) => `${name} 빼기`,
  send: "보내기", sendTo: (name) => `${name}${toward(name)} 보내기`, pickPeer: "받을 기기를 고르세요", enterCode: "연결 코드를 넣으세요", addFiles: "파일을 추가하세요",
  incoming: (name) => `${name}에서 파일을 보냅니다`, andMore: (name, n) => (n > 1 ? `${name} 외 ${n - 1}개` : name), pin: "확인 번호", reject: "거절", accept: "받기",
  connecting: "연결하는 중", waiting: "상대가 받기를 누르면 시작합니다", saving: "마무리하는 중", sendingTo: (name) => `${name}${toward(name)} 보내는 중`, receivingFrom: (name) => `${name}에서 받는 중`,
  position: (file, index, total) => `${file} · ${total}개 중 ${index}번째`, perSecond: (size) => `초당 ${size}`, left: (time) => `${time} 남음`, stop: "중단",
  seconds: (n) => `${n}초`, minutes: (n) => `${n}분`, hours: (n, m) => `${n}시간 ${m}분`,
  sent: (name, n) => `${name}${toward(name)} ${n}개 보냈습니다`, received: (name, n) => `${name}에서 ${n}개 받았습니다`, partly: (n) => `${n}개는 저장했습니다`, openFolder: "폴더 열기", close: "닫기",
  settings: "설정", name: "이 기기의 이름", folder: "저장 폴더", change: "바꾸기", autostart: "PC를 켜면 자동으로 켜기", autostartMac: "Mac을 켜면 자동으로 켜기", background: "창을 닫아도 계속 받기", quit: "PeerSend 끝내기", turnOn: "켜기", remote: "멀리 있는 기기와 연결",
  server: "터널 서버", publicServer: "공개 서버", ownServer: "직접 설치한 서버", address: "서버 주소", key: "접속 키", keySaved: "저장됨", noKey: "없으면 비워 두세요", cancel: "취소", save: "저장",
  licenses: "오픈소스 라이선스", version: (v) => `버전 ${v}`, newVersion: (v) => `새 버전 ${v}`,
  off: "멀리 있는 기기와 연결이 꺼져 있습니다", lost: "PeerSend가 꺼졌습니다", denied: "PeerSend 프로그램에서 여세요", reopen: "PeerSend 열기", starting: "연결하는 중",
  remoteErrors: { denied: "접속 키가 맞지 않습니다", too_many: "너무 많이 시도했습니다. 잠시 뒤 다시 연결합니다", full: "터널 서버가 가득 찼습니다" }, remoteConnect: "터널 서버에 연결하는 중",
  errors: {
    declined: "상대가 거절했습니다", busy: "상대가 다른 파일을 주고받는 중입니다", space: "저장할 공간이 부족합니다", timeout: "상대가 답하지 않았습니다",
    cancelled: "중단했습니다", cancelled_by_peer: "상대가 중단했습니다", lost: "연결이 끊겼습니다", connect: "기기에 연결하지 못했습니다", version: "상대의 PeerSend를 업데이트해야 합니다",
    file: "파일을 읽지 못했습니다", disk: "파일을 저장하지 못했습니다", gone: "기기를 찾을 수 없습니다", files: "파일은 한 번에 1000개까지 보낼 수 있습니다",
    not_found: "코드가 맞지 않거나 상대 기기가 꺼져 있습니다", own_code: "이 기기의 코드입니다", too_many: "너무 많이 시도했습니다. 10분 뒤 다시 하세요", denied: "접속 키가 맞지 않습니다",
    full: "터널 서버가 가득 찼습니다", server: "서버 주소가 올바르지 않습니다", folder: "폴더를 쓸 수 없습니다", autostart: "자동으로 켜기를 바꾸지 못했습니다", move_app: "PeerSend를 응용 프로그램 폴더로 옮긴 뒤 켜세요", other: "문제가 생겼습니다",
  },
  launch: { open: "PeerSend 열기", help: "열리지 않으면 먼저 설치하세요", get: (os) => `${os}용 받기`, others: "다른 기기", download: "받기", app: "휴대폰에서는 앱을 쓰세요", soon: "2.0 준비 중", soonApp: "휴대폰 앱 2.0은 준비 중입니다", ended: "1.x는 지원이 끝났습니다. 2.0을 설치하세요." },
};

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const en = {
  nearby: "Nearby", far: "Far away", found: (n) => `${plural(n, "device")} found`, searching: "Searching", refresh: "Search again",
  noPeers: "No devices nearby", peerCode: "Code shown on the other device", myCode: "My code", copy: "Copy", copied: "Copied",
  files: "Files to send", count: (n) => plural(n, "file"), drop: "Drop files here or click to choose", dropNow: "Drop here", adding: (n) => `Adding ${plural(n, "file")}`, clear: "Clear", remove: (name) => `Remove ${name}`,
  send: "Send", sendTo: (name) => `Send to ${name}`, pickPeer: "Choose a device", enterCode: "Enter the code", addFiles: "Add files",
  incoming: (name) => `${name} is sending you files`, andMore: (name, n) => (n > 1 ? `${name} and ${n - 1} more` : name), pin: "Confirmation number", reject: "Decline", accept: "Accept",
  connecting: "Connecting", waiting: "Starts when the other device accepts", saving: "Finishing", sendingTo: (name) => `Sending to ${name}`, receivingFrom: (name) => `Receiving from ${name}`,
  position: (file, index, total) => `${file} · ${index} of ${total}`, perSecond: (size) => `${size}/s`, left: (time) => `${time} left`, stop: "Stop",
  seconds: (n) => `${n}s`, minutes: (n) => `${n} min`, hours: (n, m) => `${n} h ${m} min`,
  sent: (name, n) => `Sent ${plural(n, "file")} to ${name}`, received: (name, n) => `Received ${plural(n, "file")} from ${name}`, partly: (n) => `${plural(n, "file")} saved`, openFolder: "Open folder", close: "Close",
  settings: "Settings", name: "Name of this device", folder: "Save to", change: "Change", autostart: "Open at login", autostartMac: "Open at login", background: "Keep receiving when the window is closed", quit: "Quit PeerSend", turnOn: "Turn on", remote: "Connect to devices far away",
  server: "Tunnel server", publicServer: "Public server", ownServer: "My own server", address: "Server address", key: "Access key", keySaved: "Saved", noKey: "Leave empty if there is none", cancel: "Cancel", save: "Save",
  licenses: "Open source licenses", version: (v) => `Version ${v}`, newVersion: (v) => `New version ${v}`,
  off: "Connecting to devices far away is off", lost: "PeerSend is not running", denied: "Use the PeerSend program", reopen: "Open PeerSend", starting: "Connecting",
  remoteErrors: { denied: "The access key is wrong", too_many: "Too many tries. Reconnecting soon", full: "The tunnel server is full" }, remoteConnect: "Connecting to the tunnel server",
  errors: {
    declined: "The other device declined", busy: "The other device is busy", space: "Not enough space", timeout: "No answer from the other device",
    cancelled: "Stopped", cancelled_by_peer: "The other device stopped", lost: "The connection was lost", connect: "Could not connect to the device", version: "PeerSend on the other device needs an update",
    file: "Could not read the file", disk: "Could not save the file", gone: "The device is gone", files: "You can send up to 1000 files at once",
    not_found: "The code is wrong or the other device is off", own_code: "That is the code of this device", too_many: "Too many tries. Try again in 10 minutes", denied: "The access key is wrong",
    full: "The tunnel server is full", server: "That is not a valid server address", folder: "The folder cannot be used", autostart: "Could not change opening at login", move_app: "Move PeerSend to the Applications folder first", other: "Something went wrong",
  },
  launch: { open: "Open PeerSend", help: "If it does not open, install it first", get: (os) => `Get it for ${os}`, others: "Other devices", download: "Get", app: "Use the app on your phone", soon: "2.0 coming soon", soonApp: "The 2.0 phone app is on the way", ended: "1.x is no longer supported. Please install 2.0." },
};

export const browserLanguage = () => ((navigator.languages?.[0] || navigator.language || "").toLowerCase().startsWith("ko") ? "ko" : "en");
export const textFor = (language) => (language === "ko" ? ko : en);

export function size(bytes) {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes, unit = 0;
  while (value >= 1000 && unit < units.length - 1) { value /= 1000; unit++; }
  return `${unit && value < 100 ? value.toFixed(1).replace(/\.0$/, "") : Math.round(value)} ${units[unit]}`;
}

export function duration(t, seconds) {
  if (seconds < 60) return t.seconds(Math.max(1, seconds));
  const minutes = Math.round(seconds / 60);
  return minutes < 60 ? t.minutes(minutes) : t.hours(Math.floor(minutes / 60), minutes % 60);
}

export const systems = { windows: "Windows", macos: "macOS", linux: "Linux", android: "Android", ios: "iPhone", ipados: "iPad" };
export const spaced = (code) => `${code.slice(0, code.length / 2)} ${code.slice(code.length / 2)}`;
