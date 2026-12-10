#!/bin/sh
# Baut das Mac-Disk-Image von Maschine MK1 - Re:Connect (nur auf macOS, braucht hdiutil).
#
#   python3 installer/make_mac_app.py      (legt dist_mac/Maschine MK1 - Re-Connect Installer.app an und release/...-Mac.zip)
#   sh installer/build_mac_dmg.sh          -> release/Maschine-MK1-ReConnect-<Version>-Mac.dmg
#
# Inhalt der DMG: "Maschine MK1 - Re-Connect Installer.app" (mit dem Editor Re-Edit MK1.app darin, den der Installer nach
# /Programme legt), Verknuepfung auf /Applications, "LIES MICH - READ ME.txt", LICENSE.txt, THIRD_PARTY_NOTICES.txt,
# licenses/. Nicht beglaubigt (beim ersten Start
# Rechtsklick > Oeffnen bzw. Systemeinstellungen > Datenschutz & Sicherheit > Dennoch oeffnen).
set -eu
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

if [ "$(uname)" != "Darwin" ]; then
  echo "build_mac_dmg.sh laeuft nur auf macOS (hdiutil). Unter Windows: installer/make_mac_app.py baut die ZIP." >&2
  exit 1
fi

VER="$(python3 -c 'import sys; sys.path.insert(0, "installer"); import build_programs as b; print(b.VERSION_TAG)')"
APPS="Maschine MK1 - Re-Connect Installer.app"
OUT="$ROOT/release/Maschine-MK1-ReConnect-$VER-Mac.dmg"

OLDIFS="$IFS"; IFS="|"
for a in $APPS; do
  if [ ! -x "dist_mac/$a/Contents/MacOS/$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "dist_mac/$a/Contents/Info.plist")" ]; then
    echo "fehlt oder nicht ausfuehrbar: dist_mac/$a - zuerst: python3 installer/make_mac_app.py" >&2
    exit 1
  fi
done
IFS="$OLDIFS"
[ -f "dist_mac/LIES MICH - READ ME.txt" ] || { echo "fehlt: dist_mac/LIES MICH - READ ME.txt" >&2; exit 1; }

STAGE="$(mktemp -d -t mk1reconnect_dmg)"
trap 'rm -rf "$STAGE"' EXIT INT TERM
VOLDIR="$STAGE/Maschine MK1 - Re-Connect"
mkdir -p "$VOLDIR"

IFS="|"
for a in $APPS; do
  ditto "dist_mac/$a" "$VOLDIR/$a"
  plutil -lint "$VOLDIR/$a/Contents/Info.plist" >/dev/null
done
IFS="$OLDIFS"
ln -s /Applications "$VOLDIR/Applications"
cp "dist_mac/LIES MICH - READ ME.txt" "$VOLDIR/LIES MICH - READ ME.txt"
cp LICENSE "$VOLDIR/LICENSE.txt"
cp installer/THIRD_PARTY_NOTICES.txt "$VOLDIR/THIRD_PARTY_NOTICES.txt"
cp -R installer/licenses "$VOLDIR/licenses"
xattr -cr "$VOLDIR" 2>/dev/null || true

# Kontrolle: keine NI-Firmware (bekannte SHA-256) im Image
# (NIs FW 17 der MK1, 5266 Byte, steckt in NIs Treiberpaketen)
NI1=cc137643459bd0d18248cb33ff54816d62cf78477f2f0a88e94728f4d7839310
if find "$VOLDIR" -type f -size +4k -size -10k -exec shasum -a 256 {} + | grep -E "$NI1" >/dev/null; then
  echo "ABBRUCH: NI-Firmware im DMG-Inhalt gefunden" >&2
  exit 1
fi

mkdir -p "$ROOT/release"
rm -f "$OUT"
hdiutil create -volname "Maschine MK1 - Re-Connect" -srcfolder "$VOLDIR" -fs HFS+ -format UDZO -imagekey zlib-level=9 -ov "$OUT"
hdiutil verify "$OUT"
echo "Fertig: $OUT ($(du -h "$OUT" | cut -f1))"
