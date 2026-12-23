#!/usr/bin/env bash
# Run a command with the M2K software installed by hil/m2k_install.sh (brief 365), from the repository root:
#   hil/m2k_env.sh python -m hil.m2k_listen check
set -euo pipefail
home="${FDA_M2K_HOME:-$HOME/.local/opt/m2k}"
[ -x "$home/venv/bin/python" ] || { echo "no M2K venv in $home: run hil/m2k_install.sh" >&2; exit 2; }
export PATH="$home/venv/bin:$PATH"
export LD_LIBRARY_PATH="$home/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cd "$(dirname "$(dirname "$(readlink -f "$0")")")"
exec "$@"
