#!/usr/bin/env bash
# PeerSend APT 저장소를 등록하고 peersend-tunnel을 설치한다 (Debian, Ubuntu)
#   sudo bash -c "$(curl -fsSL https://rhkr8521.github.io/PeerSend/tunnel.sh)"
main() {
  set -euo pipefail
  local package="peersend-tunnel"
  local site="${PEERSEND_SITE:-https://rhkr8521.github.io/PeerSend}" keyring=/usr/share/keyrings/peersend-archive-keyring.gpg tmp
  # 서버의 언어에 맞춰 한 언어로만 알린다
  local ko=""
  case "${LANGUAGE:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in ko*) ko="$(locale charmap 2>/dev/null || true)" ;; esac
  say() { if [[ "$ko" == UTF-8 ]]; then echo "$2"; else echo "$1"; fi; }  # 영어 한국어
  die() { echo "[ERR] $(say "$@")" >&2; exit 1; }
  [[ "$(id -u)" == 0 ]] || die "Run this with sudo." "sudo로 실행하세요."
  command -v apt-get >/dev/null || die "This works only on Debian and Ubuntu." "Debian이나 Ubuntu에서만 쓸 수 있습니다."
  case "$(dpkg --print-architecture)" in amd64|arm64) ;; *) die "This works only on 64-bit x86 and ARM." "64비트 x86이나 ARM에서만 쓸 수 있습니다." ;; esac
  if [[ "$package" == peersend ]] && dpkg --compare-versions "$(dpkg-query -W -f '${Version}' libc6)" lt 2.35; then
    die "This needs Ubuntu 22.04 or Debian 12, or later." "Ubuntu 22.04나 Debian 12 이상에서만 쓸 수 있습니다."
  fi

  tmp="$(mktemp)"
  # shellcheck disable=SC2064
  trap "rm -f '$tmp'" EXIT
  # Ubuntu 데스크톱에는 curl이, 서버에는 wget이 없을 수 있다
  if command -v curl >/dev/null; then
    curl -fsSL --retry 3 -o "$tmp" "$site/peersend-archive-keyring.gpg"
  else
    wget -q -O "$tmp" "$site/peersend-archive-keyring.gpg"
  fi
  install -d -m 0755 /usr/share/keyrings
  install -m 0644 "$tmp" "$keyring"
  echo "deb [signed-by=$keyring] $site/repo stable main" >/etc/apt/sources.list.d/peersend.list
  apt-get update
  # curl ... | sudo bash로 실행하면 질문에 답할 수 없다. 그때는 설치만 하고, 설정하는 명령은 패키지가 알려 준다
  if [[ -t 0 ]]; then
    apt-get install -y "$package"
  else
    DEBIAN_FRONTEND=noninteractive apt-get install -y "$package"
  fi
  [[ "$package" != peersend ]] || { echo; say "Open PeerSend from your applications." "프로그램 목록에서 PeerSend를 누르세요."; }
}
main "$@"
