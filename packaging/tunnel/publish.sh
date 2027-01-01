#!/usr/bin/env bash
# 사용법: packaging/tunnel/publish.sh <.deb 폴더> <gh-pages 폴더>
#
# APT 저장소(repo/), 공개키, 설치 스크립트를 만든다. 서명할 키는 gpg에 들어 있어야 한다.
set -euo pipefail
umask 022
DIST="$(realpath "${1:?usage: $0 <dist_dir> <pages_dir>}")" PAGES="$(realpath "${2:?usage: $0 <dist_dir> <pages_dir>}")"
HERE="$(cd "$(dirname "$0")" && pwd)"
KEYRING="$PAGES/peersend-archive-keyring.gpg"

# 키가 바뀌면 쓰던 사람은 업데이트를 받지 못한다
fingerprints() { gpg --batch --with-colons "$@" 2>/dev/null | awk -F: '$1 == "pub" || $1 == "sec" { on = 1 } $1 == "fpr" && on { print $10; on = 0 }'; }
signer="$(fingerprints --list-secret-keys)"
[[ "$signer" =~ ^[0-9A-F]{40}$ ]] || { echo "[ERR] gpg에 서명할 키가 하나만 있어야 합니다." >&2; exit 1; }
if [[ -f "$KEYRING" && "$(fingerprints --show-keys "$KEYRING")" != "$signer" ]]; then
  echo "[ERR] 서명 키가 배포된 공개키와 다릅니다." >&2; exit 1
fi
"$HERE/apt_repo.sh" "$DIST" "$PAGES/repo"
gpg --batch --yes --output "$KEYRING" --export "$signer"
cp "$HERE/site/install.sh" "$HERE/site/index.html" "$PAGES/"
touch "$PAGES/.nojekyll"
