#!/usr/bin/env bash
# PeerSend APT 저장소를 등록하고 터널 서버를 설치한다 (Debian, Ubuntu)
#   sudo bash -c "$(curl -fsSL https://rhkr8521.github.io/PeerSend/install.sh)"
main() {
  set -euo pipefail
  local site="${PEERSEND_SITE:-https://rhkr8521.github.io/PeerSend}" keyring=/usr/share/keyrings/peersend-archive-keyring.gpg tmp
  die() { echo "[ERR] $*" >&2; exit 1; }
  [[ "$(id -u)" == 0 ]] || die "sudo로 실행하세요. (run with sudo)"
  command -v apt-get >/dev/null || die "Debian이나 Ubuntu에서만 쓸 수 있습니다. (Debian or Ubuntu only)"
  case "$(dpkg --print-architecture)" in amd64|arm64) ;; *) die "64비트 x86이나 ARM에서만 쓸 수 있습니다. (amd64 or arm64 only)" ;; esac

  tmp="$(mktemp)"
  # shellcheck disable=SC2064
  trap "rm -f '$tmp'" EXIT
  curl -fsSL --retry 3 -o "$tmp" "$site/peersend-archive-keyring.gpg"
  install -d -m 0755 /usr/share/keyrings
  install -m 0644 "$tmp" "$keyring"
  echo "deb [signed-by=$keyring] $site/repo stable main" >/etc/apt/sources.list.d/peersend.list
  apt-get update
  # curl ... | sudo bash로 실행하면 질문에 답할 수 없다. 그때는 설치만 하고, 설정하는 명령은 패키지가 알려 준다
  if [[ -t 0 ]]; then
    apt-get install -y peersend-tunnel
  else
    DEBIAN_FRONTEND=noninteractive apt-get install -y peersend-tunnel
  fi
}
main "$@"
