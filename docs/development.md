# 개발 문서

| 폴더 | 내용 |
|---|---|
| `peersend.py`, `engine/` | Windows, macOS, Linux 프로그램 |
| `desktop/` | 프로그램의 창, 트레이 메뉴, 파일이 올 때 뜨는 작은 창. 운영체제에 든 WebView2(Windows), WKWebView(macOS), WebKitGTK(Linux)로 `web/`의 화면을 보여 줍니다 |
| `web/` | 프로그램의 화면. 웹사이트에서는 프로그램을 열거나 내려받기만 합니다 |
| `Android/`, `iOS/` | 휴대폰 앱 |
| `tunnel/` | 터널 서버 `peersend-tunnel` (Go) |
| `homepage/` | 홈페이지 |
| `packaging/` | 설치 파일과 APT 저장소 |
| `docs/protocol.md` | 통신 방식 |

## 실행과 테스트

```bash
(cd web && npm ci && npm run build)
pip install -r requirements.txt
python peersend.py
```

```bash
pip install -r tests/requirements.txt
(cd tunnel && go build -o ../dist/peersend-tunnel . && go test ./...)
PEERSEND_TUNNEL_BIN=$PWD/dist/peersend-tunnel python -m pytest -n 4
```

Linux에서 소스로 실행하려면 `python3-gi gir1.2-webkit2-4.1 gir1.2-ayatanaappindicator3-0.1`이 있어야 창이 뜹니다. Windows에서는 먼저 `packaging/windows/build_window.ps1`을 실행합니다. 창을 띄울 수 없으면 브라우저로 엽니다. `PEERSEND_WINDOW=0`이면 아무것도 띄우지 않습니다.

`python tests/window.py 폴더`는 실제 창을 띄워 마우스로 눌러 보고 사진을 남깁니다.

PR을 올리면 모든 플랫폼의 프로그램을 만들어 켜 보고, Android 에뮬레이터와 iPhone 시뮬레이터에서 PC와 파일을 주고받습니다.

## 배포

`main`에 넣으면 홈페이지와 웹이 바로 공개됩니다. 나머지는 태그를 올리면 모든 테스트를 통과한 뒤 배포합니다.

| 태그 | 배포하는 것 |
|---|---|
| `v2.1.0` | Windows, macOS, Linux용 PeerSend(GitHub Releases). Linux용은 APT에도 올립니다 |
| `android-v2.1.0` | 서명한 Android APK. `v2.1.0` 릴리스에 더하므로 그 태그를 먼저 배포합니다 |
| `tunnel-v2.0.0` | 터널 서버(APT, GitHub Releases) |

태그의 버전은 `v`라면 `engine/version.py`와, `android-v`라면 `Android/app/build.gradle.kts`의 `versionName`과 같아야 합니다.

| 저장소 시크릿 | 쓰는 곳 |
|---|---|
| `APT_GPG_PRIVATE_KEY` | APT 저장소 서명. 바꾸면 이미 설치한 사람이 업데이트를 받지 못합니다 |
| `ANDROID_KEYSTORE` | APK 서명 키 저장소를 base64로 적은 것. 바꾸면 이미 설치한 사람은 지우고 다시 설치해야 합니다 |
| `ANDROID_KEYSTORE_PASSWORD` | 그 키 저장소의 비밀번호 |
| `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD` | 키가 여러 개이거나 키의 비밀번호가 따로 있을 때만 |

홈페이지의 Windows와 macOS 다운로드는 GitHub의 최신 릴리스로 이어집니다. Google Play와 App Store는 직접 올립니다. 휴대폰 앱이 나오면 `homepage/text.mjs`, `web/src/Launch.jsx`, `README.md`의 "준비 중"을 스토어 주소로 바꿉니다. 모두 올린 뒤 `web/public/version.json`을 바꾸면 프로그램에 새 버전 알림이 나옵니다.
