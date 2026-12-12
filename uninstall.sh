#!/usr/bin/env bash
set -eu
venv="${HOME:?}/.local/share/wa-recoverx/venv"
bin="$HOME/.local/bin/wa-recoverx"
if [[ $(readlink "$bin" || true) == "$venv/bin/wa-recoverx" ]]; then rm "$bin"; fi
if [[ -f $venv/pyvenv.cfg && -f $venv/bin/wa-recoverx ]]; then rm -rf -- "$venv"; fi
echo 'Index and exports retained. To delete the index, run wa-recoverx purge before uninstalling.'
