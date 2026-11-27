#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
ARCH_NAME="${1:-$(uname -m)}"
case "$ARCH_NAME" in
  x86_64|intel) LABEL="Intel" ;;
  arm64|apple-silicon) LABEL="AppleSilicon" ;;
  *) LABEL="$ARCH_NAME" ;;
esac
APP="dist/TEXTER Studio Pro.app"
if [[ ! -d "$APP" ]]; then
  echo "Нет $APP. Сначала соберите приложение PyInstaller." >&2
  exit 1
fi
OUT="dist/TEXTER-Studio-Pro-macOS-${LABEL}.dmg"
rm -f "$OUT"
hdiutil create -volname "TEXTER Studio Pro" -srcfolder "$APP" -ov -format UDZO "$OUT"
echo "Готово: $OUT"
