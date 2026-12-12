#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(uname -m) == x86_64 ]] || { echo 'x86_64 required'; exit 1; }
pyinstaller --noconfirm --clean --onedir --name wa-recoverx main.py
stage=$(mktemp -d); trap 'rm -rf "$stage"' EXIT
app="$stage/AppDir"
mkdir -p "$app/usr/lib" "$app/usr/bin" "$app/usr/share/applications" "$app/usr/share/icons/hicolor/scalable/apps"
cp -a dist/wa-recoverx "$app/usr/lib/"
ln -s ../lib/wa-recoverx/wa-recoverx "$app/usr/bin/wa-recoverx"
cp assets/wa-recoverx.svg "$app/usr/share/icons/hicolor/scalable/apps/"
cp packaging-linux/wa-recoverx.desktop "$app/usr/share/applications/"
if [[ ${1:-deb} == deb ]]; then
  mkdir -p "$app/DEBIAN"
  cp packaging-linux/control "$app/DEBIAN/"
  dpkg-deb --root-owner-group --build "$app" dist/wa-recoverx_1.1.0_amd64.deb
elif [[ $1 == appimage ]]; then
  cp assets/wa-recoverx.svg packaging-linux/wa-recoverx.desktop packaging-linux/AppRun "$app/"
  ARCH=x86_64 appimagetool "$app" dist/WA-RecoverX-x86_64.AppImage
else exit 1; fi
