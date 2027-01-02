<div align="center">

<img src="icon.png" width="76" alt="">

# PeerSend

**파일을 기기에서 기기로 바로.** PC와 휴대폰 사이에서<br>사진, 영상, 문서를 클라우드에 올리지 않고 보냅니다.

[![릴리스](https://img.shields.io/github/v/release/rhkr8521/PeerSend?label=%EB%A6%B4%EB%A6%AC%EC%8A%A4&color=17508f)](https://github.com/rhkr8521/PeerSend/releases/latest)
[![테스트](https://img.shields.io/github/actions/workflow/status/rhkr8521/PeerSend/test.yml?branch=main&label=%ED%85%8C%EC%8A%A4%ED%8A%B8)](https://github.com/rhkr8521/PeerSend/actions/workflows/test.yml)
![PC](https://img.shields.io/badge/PC-Windows%20%7C%20macOS%20%7C%20Linux-5a6d83)
![휴대폰](https://img.shields.io/badge/%ED%9C%B4%EB%8C%80%ED%8F%B0-Android%20%7C%20iPhone-5a6d83)

[**홈페이지**](https://www.peersend.kro.kr) · [설치](#설치) · [사용법](#사용법) · [터널 서버](#내-터널-서버-만들기) · [개발 문서](docs/development.md)

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/pc-dark.png">
  <img src="docs/images/pc-light.png" width="860" alt="PC 화면. 왼쪽에 가까운 기기 목록과 내 연결 코드가, 오른쪽에 보낼 파일이 보입니다.">
</picture>

</div>

## 특징

| | |
|---|---|
| **가까운&nbsp;기기** | 같은 네트워크의 기기가 목록에 나옵니다. 인터넷이 없어도 됩니다. |
| **멀리&nbsp;있는&nbsp;기기** | 상대 기기의 여섯 자리 코드를 넣으면 연결됩니다. |
| **암호화** | 보내는 기기에서 잠그고 받는 기기에서 엽니다. 터널 서버도 내용을 볼 수 없습니다. |
| **확인하고&nbsp;받기** | 받는 사람이 수락하기 전에는 아무것도 저장하지 않습니다. 양쪽에 나오는 확인 번호로 상대를 확인합니다. |
| **가입&nbsp;없음** | 계정이 필요 없고, 파일을 서버에 저장하지 않습니다. |

<table>
  <tr>
    <td width="50%"><img src="docs/images/request.png" alt="PC에서 받는 화면. 보낸 기기, 파일, 확인 번호와 거절, 받기 버튼이 보입니다."></td>
    <td width="50%"><img src="docs/images/app.png" alt="휴대폰 앱. 가까운 기기 목록, 연결 코드, 받기 화면이 보입니다."></td>
  </tr>
  <tr>
    <td align="center">PC에서 받기</td>
    <td align="center">휴대폰 앱</td>
  </tr>
</table>

## 설치

| 기기 | 받기 |
|---|---|
| **Windows** 10 이상 | [설치 파일](https://github.com/rhkr8521/PeerSend/releases/latest/download/PeerSend-Setup.exe) |
| **macOS** | [Apple 칩](https://github.com/rhkr8521/PeerSend/releases/latest/download/PeerSend-macos-arm64.dmg) · [Intel](https://github.com/rhkr8521/PeerSend/releases/latest/download/PeerSend-macos-x64.dmg) |
| **Linux** | [아래 명령](#linux) |
| **Android** 10 이상 | [Google Play](https://play.google.com/store/apps/details?id=com.rhkr8521.p2ptransfer) · [APK](https://github.com/rhkr8521/PeerSend/releases/latest/download/PeerSend.apk) |
| **iPhone, iPad** iOS 16 이상 | [App Store](https://apps.apple.com/app/id6761671034) |

> [!IMPORTANT]
> 2.0은 1.x와 연결되지 않습니다. 쓰는 기기를 모두 2.0으로 업데이트하세요.

Windows와 Mac용 파일에는 아직 유료 인증서 서명이 없어 처음 열 때 경고가 나옵니다. Windows는 **추가 정보 > 실행**을, Mac은 **시스템 설정 > 개인정보 보호 및 보안 > 그래도 열기**를 누르세요.

### Linux

Ubuntu 22.04 이상과 Debian 12 이상에서 쓸 수 있습니다. 일반 PC(x86)와 ARM 모두 됩니다.

```bash
sudo bash -c "$(wget -qO- https://rhkr8521.github.io/PeerSend/install.sh)"
```

| 할 일 | 명령 |
|---|---|
| 업데이트 | `sudo apt update && sudo apt install peersend` |
| 방화벽(ufw) 열기 | `sudo ufw allow PeerSend` |
| 삭제 | `sudo apt remove peersend` |

업데이트하면 켜져 있던 PeerSend가 꺼지므로 전송이 끝난 뒤에 하세요.

## 사용법

1. 두 기기에서 PeerSend를 엽니다.
2. 보낼 파일을 고릅니다. PC에서는 파일이나 폴더를 끌어다 놓아도 됩니다.
3. 기기를 고릅니다. 다른 네트워크에 있다면 **멀리 있는 기기**에서 상대의 코드를 넣습니다.
4. 받는 기기에서 확인 번호가 같은지 보고 **받기**를 누릅니다.

> [!NOTE]
> PC는 PeerSend 화면이 열려 있는 동안 받을 수 있습니다. iPhone은 앱에서 나가면 30초쯤 뒤 전송이 멈추므로, 큰 파일을 주고받을 때는 앱을 열어 두세요.

## 내 터널 서버 만들기

멀리 있는 기기는 공개 터널 서버 `tunnel.peersend.rhkr8521.com`을 거쳐 연결됩니다. 따로 설정할 것은 없습니다. 직접 운영하려면 아래를 준비하세요.

- Ubuntu 20.04 이상이나 Debian 11 이상 서버
- 서버를 가리키는 도메인. Cloudflare라면 프록시를 끄고 **DNS 전용**(회색 구름)으로 둡니다.
- 열린 TCP `443` 포트

```bash
sudo bash -c "$(curl -fsSL https://rhkr8521.github.io/PeerSend/tunnel.sh)"
```

도메인과 접속 키를 쓸지 묻고, HTTPS 인증서는 자동으로 받습니다. 설치가 끝나면 앱의 **설정 > 터널 서버**에 주소를 넣으세요. 보내는 기기와 받는 기기가 같은 서버를 써야 합니다.

| 할 일 | 명령 |
|---|---|
| 상태 보기 | `sudo peersend-tunnel status` |
| 접속 키 보기 | `sudo peersend-tunnel key` |
| 설정 바꾸기 | `sudo dpkg-reconfigure peersend-tunnel` |
| 로그 보기 | `sudo journalctl -u peersend-tunnel -f` |
| 업데이트 | `sudo apt update && sudo apt install peersend-tunnel` |

## 더 알아보기

- [통신 방식](docs/protocol.md): 기기 찾기, 암호화, 터널 서버
- [개발 문서](docs/development.md): 폴더 구조, 테스트, 배포 방법
- [개인정보처리방침](https://www.peersend.kro.kr/privacy) · [사용한 오픈소스](https://www.peersend.kro.kr/open-source-licenses)

문제를 찾았다면 [이슈](https://github.com/rhkr8521/PeerSend/issues)에 남겨 주세요. 접속 키와 연결 코드는 지워 주세요.
