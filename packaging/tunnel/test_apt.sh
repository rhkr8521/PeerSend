#!/usr/bin/env bash
# 사용법: packaging/tunnel/test_apt.sh <이전 버전 .deb 폴더> <새 버전 .deb 폴더> <이미지>...
#
# 시험 키로 저장소를 만들어, 실제 배포판 컨테이너에서 apt로 설치하고 업데이트해 본다.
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
quiet() { "$@" >/tmp/out 2>&1 || { cat /tmp/out; exit 1; }; }
version() { dpkg-query -W -f '${db:Status-Abbrev}${Version}' peersend-tunnel; }
quiet apt-get update
quiet apt-get install -y --no-install-recommends ca-certificates curl
curl -fsSL "$SITE/old/install.sh" >/tmp/install.sh
quiet env PEERSEND_SITE="$SITE/old" bash </tmp/install.sh
first="$(version)"
grep "dpkg-reconfigure peersend-tunnel" /tmp/out >/dev/null
printf 'DOMAIN=tunnel.example.com\nACCESS_KEY=keep-me\n' >/etc/default/peersend-tunnel
sed -i 's#/old/repo#/new/repo#' /etc/apt/sources.list.d/peersend.list
quiet apt-get update
if grep -E '^(W|E):' /tmp/out; then exit 1; fi
quiet apt-get install -y peersend-tunnel
[[ "$(version)" != "$first" && "$(peersend-tunnel key)" == keep-me ]]
quiet apt-get purge -y peersend-tunnel
[[ ! -e /etc/default/peersend-tunnel ]]
CHECK
failed=0
for image in "$@"; do
  if docker run --rm --network host -e SITE="http://127.0.0.1:$port" -v "$WORK/check.sh:/check.sh:ro" "$image" bash /check.sh; then echo "[OK] $image"; else echo "[ERR] $image" >&2; exit 1; fi &
done
for job in $(jobs -p); do [[ "$job" == "$server" ]] || wait "$job" || failed=1; done
exit "$failed"
