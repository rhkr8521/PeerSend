#!/usr/bin/env bash
# 사용법: packaging/linux/build_deb.sh <version> <build.sh가 만든 PeerSend 폴더> [출력 폴더]
set -euo pipefail
umask 022
VERSION="${1:-}" PROGRAM="${2:-}" HERE="$(cd "$(dirname "$0")" && pwd)"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && -x "$PROGRAM/PeerSend" ]] || { echo "usage: $0 <version> <PeerSend folder> [outdir]" >&2; exit 1; }
OUT="${3:-$HERE/../../dist}" ARCH="$(dpkg --print-architecture)"
PKG="$(mktemp -d)"
trap 'rm -rf "$PKG"' EXIT
mkdir -p "$OUT" "$PKG"/{DEBIAN,usr/bin,usr/lib/peersend}
cp -a "$PROGRAM/." "$PKG/usr/lib/peersend/"
ln -s ../lib/peersend/PeerSend "$PKG/usr/bin/peersend"
install -D -m 0644 "$HERE/peersend.desktop" "$PKG/usr/share/applications/peersend.desktop"
install -D -m 0644 "$HERE/../../icon.png" "$PKG/usr/share/icons/hicolor/512x512/apps/peersend.png"
install -D -m 0644 "$HERE/ufw.profile" "$PKG/etc/ufw/applications.d/peersend"
find "$PKG" -type d -exec chmod 0755 {} +
find "$PKG" -type f -exec chmod 0644 {} +
chmod 0755 "$PKG/usr/lib/peersend/PeerSend"

echo /etc/ufw/applications.d/peersend >"$PKG/DEBIAN/conffiles"
install -m 0755 "$HERE/prerm" "$PKG/DEBIAN/prerm"
# 묶은 라이브러리는 만든 배포판의 libc가 있어야 켜진다
sed -e "s/@VERSION@/$VERSION/; s/@ARCH@/$ARCH/; s/@LIBC@/$(getconf GNU_LIBC_VERSION | cut -d' ' -f2)/; s/@SIZE@/$(du -sk "$PKG/usr" | cut -f1)/" "$HERE/control" >"$PKG/DEBIAN/control"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$HERE" log -1 --format=%ct 2>/dev/null || date +%s)}"
dpkg-deb --root-owner-group -Zxz --build "$PKG" "$OUT/peersend_${VERSION}_${ARCH}.deb"
