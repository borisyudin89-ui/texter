#!/bin/bash
# Build a real macOS installer that copies the app into /Applications.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
ARCH_NAME="${1:-$(uname -m)}"
case "$ARCH_NAME" in
  x86_64|intel) LABEL="Intel"; HOST_ARCH="x86_64" ;;
  arm64|apple-silicon) LABEL="AppleSilicon"; HOST_ARCH="arm64" ;;
  *) echo "Неизвестная архитектура: $ARCH_NAME" >&2; exit 1 ;;
esac

APP="dist/TEXTER Studio Pro.app"
VERSION="$(python3 -c "import pathlib,re; t=pathlib.Path('texter/__init__.py').read_text(); print(re.search(r'__version__ = \"([^\"]+)\"', t).group(1))")"
if [[ ! -d "$APP" ]]; then
  echo "Нет $APP. Сначала соберите приложение PyInstaller." >&2
  exit 1
fi
if [[ ! -x "$APP/Contents/MacOS/Texter" ]]; then
  echo "В $APP нет программы. Это не установщик и не рабочее приложение." >&2
  exit 1
fi

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/resources"

cat > "$STAGE/resources/welcome.txt" <<EOF
TEXTER Studio Pro поставит программу в папку «Программы».

Распознавание идёт на этом компьютере. Запись никуда не отправляется.
После установки откройте TEXTER Studio Pro из папки «Программы» или через Launchpad.
EOF

cat > "$STAGE/distribution.xml" <<EOF
<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
    <title>TEXTER Studio Pro</title>
    <welcome file="welcome.txt" mime-type="text/plain"/>
    <options customize="never" require-scripts="false" hostArchitectures="${HOST_ARCH}"/>
    <domains enable_localSystem="true"/>
    <choices-outline>
        <line choice="app"/>
    </choices-outline>
    <choice id="app" title="TEXTER Studio Pro" description="Установить программу в папку «Программы».">
        <pkg-ref id="ru.borisyudin.texter"/>
    </choice>
    <pkg-ref id="ru.borisyudin.texter" version="${VERSION}" auth="root">component.pkg</pkg-ref>
</installer-gui-script>
EOF

pkgbuild \
  --component "$APP" \
  --identifier ru.borisyudin.texter \
  --version "$VERSION" \
  --install-location /Applications \
  "$STAGE/component.pkg"

OUT="dist/TEXTER-Studio-Pro-macOS-${LABEL}.pkg"
rm -f "$OUT"
productbuild \
  --distribution "$STAGE/distribution.xml" \
  --resources "$STAGE/resources" \
  --package-path "$STAGE" \
  "$OUT"

pkgutil --expand "$OUT" "$STAGE/expanded"
if [[ ! -f "$STAGE/expanded/Distribution" ]]; then
  echo "$OUT не является установщиком." >&2
  exit 1
fi
if ! grep -q "ru.borisyudin.texter" "$STAGE/expanded/Distribution"; then
  echo "В установщике нет пакета программы." >&2
  exit 1
fi
echo "Готово: $OUT"
