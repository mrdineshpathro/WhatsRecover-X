#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ $EUID == 0 ]]; then echo 'Install as your desktop user, not root.'; exit 1; fi
if command -v apt-get >/dev/null; then
  packages=(python3 python3-venv adb ffmpeg tesseract-ocr libgl1 libegl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-xinerama0 libdbus-1-3 libpulse0)
  installer=(sudo apt-get install)
elif command -v pacman >/dev/null; then
  packages=(python android-tools ffmpeg tesseract tesseract-data-eng libglvnd libxkbcommon-x11 xcb-util-cursor xcb-util-wm xcb-util-keysyms libpulse)
  installer=(sudo pacman -S --needed)
else
  packages=()
fi
if ((${#packages[@]})); then
  echo "System dependencies: ${packages[*]}"
  read -rp 'Check and install missing packages with sudo? [y/N] ' answer
  if [[ $answer =~ ^[Yy]$ ]]; then "${installer[@]}" "${packages[@]}"; fi
fi
python3 -c 'import sys; assert sys.version_info >= (3,10), "Python 3.10+ required"'
prefix="$HOME/.local/share/wa-recoverx"
bin="$HOME/.local/bin/wa-recoverx"
if [[ -e $bin || -L $bin ]] && [[ $(readlink "$bin" || true) != "$prefix/venv/bin/wa-recoverx" ]]; then echo "$bin already exists"; exit 1; fi
read -rp "Install the GUI and CLI into $prefix/venv from this checkout and PyPI? [y/N] " answer
[[ $answer =~ ^[Yy]$ ]] || exit 1
python3 -m venv "$prefix/venv"
"$prefix/venv/bin/python" -m pip install --upgrade '.[gui]'
mkdir -p "$(dirname "$bin")"
ln -sfn "$prefix/venv/bin/wa-recoverx" "$bin"
"$bin" doctor
echo 'Add ~/.local/bin to PATH if needed, then run wa-recoverx gui'
