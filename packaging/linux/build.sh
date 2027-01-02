#!/usr/bin/env bash
# 사용법: packaging/linux/build.sh [출력 폴더]   (Node와 pyinstaller가 필요하다)
#
# 출력 폴더의 PeerSend/에 프로그램을 만든다. 만든 배포판보다 오래된 곳에서는 켜지지 않으므로 Ubuntu 22.04에서 만든다.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$(realpath -m "${1:-$ROOT/dist/linux}")"
command -v pyinstaller >/dev/null || { echo "error: pyinstaller is not installed. Run: python3 -m pip install pyinstaller" >&2; exit 1; }
cd "$ROOT"
(cd web && npm ci --no-fund && npm run build)  # 예전에 만든 화면이 들어가지 않도록 늘 새로 만든다
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
pyinstaller --noconfirm --clean --distpath "$OUT" --workpath "$WORK" packaging/linux/PeerSendStandalone.spec
echo "Created $OUT/PeerSend"
