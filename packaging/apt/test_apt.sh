#!/usr/bin/env bash
# 사용법: packaging/apt/test_apt.sh <이전 버전 .deb 폴더> <새 버전 .deb 폴더> <이미지>...
#
# 시험 키로 저장소를 만들어, 실제 배포판 컨테이너에서 터널 서버와 PeerSend를 apt로 설치하고 업데이트해 본다.
set -euo pipefail
OLD="$(realpath "$1")" NEW="$(realpath "$2")"; shift 2
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)" server=""
export GNUPGHOME="$WORK/gnupg"
cleanup() { [[ -z "$server" ]] || kill "$server" 2>/dev/null || true; gpgconf --kill all 2>/dev/null || true; rm -rf "$WORK"; }
trap cleanup EXIT
install -d -m 0700 "$GNUPGHOME"
gpg --batch --quiet --passphrase '' --quick-generate-key 'PeerSend APT test' rsa3072 sign never
mkdir -p "$WORK/www/old"
"$HERE/publish.sh" "$OLD" "$WORK/www/old" >/dev/null
cp -R "$WORK/www/old" "$WORK/www/new"
"$HERE/publish.sh" "$NEW" "$WORK/www/new"
"$HERE/publish.sh" "$NEW" "$WORK/www/new" >/dev/null  # 다시 실행해도 된다

python3 -u -m http.server --bind 127.0.0.1 --directory "$WORK/www" 0 >"$WORK/http.log" 2>&1 &
server=$!
for _ in {1..50}; do port="$(sed -nE 's/.* port ([0-9]+) .*/\1/p' "$WORK/http.log" | head -n 1)"; [[ -z "$port" ]] || break; sleep 0.1; done

cat >"$WORK/check.sh" <<'CHECK'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
echo 'APT::Install-Recommends "false";' >/etc/apt/apt.conf.d/99test
quiet() { "$@" >/tmp/out 2>&1 || { cat /tmp/out; exit 1; }; }
version() { dpkg-query -W -f '${db:Status-Abbrev}${Version}' "$1"; }
update() {
  sed -i 's#/old/repo#/new/repo#' /etc/apt/sources.list.d/peersend.list
  quiet apt-get update
  if grep -E '^(W|E):' /tmp/out; then exit 1; fi
  quiet apt-get install -y "$1"
}
quiet apt-get update
quiet apt-get install -y ca-certificates curl locales
localedef -i ko_KR -f UTF-8 ko_KR.UTF-8
curl -fsSL "$SITE/old/tunnel.sh" >/tmp/install.sh
quiet env PEERSEND_SITE="$SITE/old" bash </tmp/install.sh
first="$(version peersend-tunnel)"
grep "dpkg-reconfigure peersend-tunnel" /tmp/out >/dev/null
printf 'DOMAIN=tunnel.example.com\nACCESS_KEY=keep-me\n' >/etc/default/peersend-tunnel
update peersend-tunnel
[[ "$(version peersend-tunnel)" != "$first" && "$(peersend-tunnel key)" == keep-me ]]
quiet apt-get purge -y peersend-tunnel
[[ ! -e /etc/default/peersend-tunnel ]]
# 서버의 언어 하나로만 알린다
english="PeerSend Tunnel is installed but not set up yet" korean="PeerSend 터널 서버를 설치했습니다"
quiet env -u LC_ALL LANG=C.UTF-8 apt-get install -y peersend-tunnel
grep "$english" /tmp/out >/dev/null; if grep "$korean" /tmp/out; then exit 1; fi
quiet env -u LC_ALL LANG=ko_KR.UTF-8 apt-get install -y --reinstall peersend-tunnel
grep "$korean" /tmp/out >/dev/null; if grep "$english" /tmp/out; then exit 1; fi
quiet apt-get purge -y peersend-tunnel

quiet apt-get install -y wget
mv /usr/bin/curl /usr/bin/curl.off  # Ubuntu 데스크톱처럼
wget -qO- "$SITE/old/install.sh" >/tmp/install.sh
quiet env PEERSEND_SITE="$SITE/old" bash </tmp/install.sh
mv /usr/bin/curl.off /usr/bin/curl
first="$(version peersend)"
useradd -m person
start() { runuser -u person -- env PEERSEND_WEB_PORT="$PORT" PEERSEND_OPEN_BROWSER=0 PEERSEND_IDLE_EXIT_SECONDS=600 PEERSEND_TUNNEL=127.0.0.1:1 PEERSEND_VERSION_URL=http://127.0.0.1:1/ peersend >/tmp/app 2>&1 & }
healthy() { for _ in {1..100}; do if curl -fsS "http://127.0.0.1:$PORT/api/health" 2>/dev/null | grep '"PeerSend Engine"' >/dev/null; then return; fi; sleep 0.2; done; cat /tmp/app; exit 1; }
stopped() { if curl -s -o /dev/null "http://127.0.0.1:$PORT/api/health"; then echo "still running"; exit 1; fi; }
start; healthy
update peersend  # 켜져 있던 프로그램은 꺼지고 새 버전이 켜진다
stopped
[[ "$(version peersend)" != "$first" ]]
start; healthy
quiet apt-get purge -y peersend
stopped
[[ ! -e /usr/lib/peersend && ! -e /usr/bin/peersend && ! -e /etc/ufw/applications.d/peersend ]]
CHECK
# SYS_PTRACE: 실제 PC의 root처럼 다른 사용자의 프로그램을 확인할 수 있게 한다
failed=0 web=18800
for image in "$@"; do
  web=$((web + 1))  # 네트워크를 함께 쓰므로 포트가 달라야 한다
  if docker run --rm --network host --cap-add SYS_PTRACE -e SITE="http://127.0.0.1:$port" -e PORT="$web" -v "$WORK/check.sh:/check.sh:ro" "$image" bash /check.sh; then echo "[OK] $image"; else echo "[ERR] $image" >&2; exit 1; fi &
done
for job in $(jobs -p); do [[ "$job" == "$server" ]] || wait "$job" || failed=1; done
exit "$failed"
