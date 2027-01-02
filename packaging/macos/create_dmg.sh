#!/bin/zsh
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
APP_PATH="${1:-$ROOT_DIR/dist/macos/dist/PeerSend.app}"
OUTPUT_DMG="${2:-$ROOT_DIR/dist/macos/PeerSend.dmg}"
VOLUME_NAME="${PEERSEND_DMG_VOLUME_NAME:-PeerSend}"
TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/peersend-dmg.XXXXXX")"
STAGING_DIR="$TMP_ROOT/$VOLUME_NAME"
STAGED_APP="$STAGING_DIR/PeerSend.app"

cleanup() {
  rm -rf "$TMP_ROOT"
}
trap cleanup EXIT

if [[ ! -d "$APP_PATH" ]]; then
  echo "error: app not found: $APP_PATH" >&2
  exit 1
fi

mkdir -p "$(dirname "$OUTPUT_DMG")" "$STAGING_DIR"
# 앞에서 한 서명을 그대로 둔다
ditto "$APP_PATH" "$STAGED_APP"
codesign --verify --deep --strict "$STAGED_APP"
ln -s /Applications "$STAGING_DIR/Applications"

rm -f "$OUTPUT_DMG"
hdiutil create \
  -volname "$VOLUME_NAME" \
  -srcfolder "$STAGING_DIR" \
  -ov \
  -format UDZO \
  "$OUTPUT_DMG"

echo "Created DMG:"
echo "  $OUTPUT_DMG"
