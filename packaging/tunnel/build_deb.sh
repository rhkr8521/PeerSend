#!/usr/bin/env bash
# 사용법: packaging/tunnel/build_deb.sh <version> <amd64|arm64> <peersend-tunnel 실행 파일> [출력 폴더]
set -euo pipefail
umask 022
VERSION="${1:-}" ARCH="${2:-}" BINARY="${3:-}" HERE="$(cd "$(dirname "$0")" && pwd)"
[[ "$VERSION" =~ ^[0-9][0-9A-Za-z.+~-]*$ && "$ARCH" =~ ^(amd64|arm64)$ && -f "$BINARY" ]] || { echo "usage: $0 <version> <amd64|arm64> <binary> [outdir]" >&2; exit 1; }
OUT="${4:-$HERE/../../dist}"
PKG="$(mktemp -d)"
trap 'rm -rf "$PKG"' EXIT
mkdir -p "$OUT"
cp -R "$HERE/rootfs/." "$PKG/"
install -D -m 0755 "$BINARY" "$PKG/usr/bin/peersend-tunnel"
sed -i "s/^Version: .*/Version: $VERSION/; s/^Architecture: .*/Architecture: $ARCH/" "$PKG/DEBIAN/control"
find "$PKG" -type d -exec chmod 0755 {} +
find "$PKG" -type f ! -path "$PKG/usr/bin/*" -exec chmod 0644 {} +
chmod 0755 "$PKG"/DEBIAN/{config,postinst,prerm,postrm}
# 같은 커밋으로 다시 만들면 똑같은 파일이 나온다
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$HERE" log -1 --format=%ct 2>/dev/null || date +%s)}"
dpkg-deb --root-owner-group -Zxz --build "$PKG" "$OUT/peersend-tunnel_${VERSION}_${ARCH}.deb"
