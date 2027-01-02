#!/usr/bin/env bash
# 사용법: packaging/tunnel/build_all.sh <version> <출력 폴더>   (Go가 필요하다)
set -euo pipefail
VERSION="${1:?usage: $0 <version> <outdir>}" OUT="$(realpath -m "${2:?usage: $0 <version> <outdir>}")"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
for arch in amd64 arm64; do
  (cd "$ROOT/tunnel" && CGO_ENABLED=0 GOOS=linux GOARCH="$arch" go build -trimpath -buildvcs=false -ldflags "-s -w -X main.version=$VERSION" -o "$WORK/$arch" .)
  "$ROOT/packaging/tunnel/build_deb.sh" "$VERSION" "$arch" "$WORK/$arch" "$OUT"
done
