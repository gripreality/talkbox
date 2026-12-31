#!/usr/bin/env bash
# Run on your Linux or macOS workstation, from the extracted package.
set -euo pipefail
cd "$(dirname "$0")"
target=${1:-}
if [[ -z $target ]]; then read -rp "Pi login, e.g. alex@tts.local: " target; fi
[[ $target =~ ^[A-Za-z_][A-Za-z0-9_-]*@[A-Za-z0-9][A-Za-z0-9.-]*$ ]] || { echo "Use username@hostname or username@IPv4"; exit 2; }
tmp=$(mktemp -d)
trap 'rm -f "$tmp/LanReader-setup.tar.gz"; rmdir "$tmp"' EXIT
COPYFILE_DISABLE=1 tar czf "$tmp/LanReader-setup.tar.gz" server panel install.sh uninstall.sh
scp "$tmp/LanReader-setup.tar.gz" "$target:LanReader-setup.tar.gz"
ssh -t "$target" 'mkdir -p LanReader-setup && tar xzf LanReader-setup.tar.gz -C LanReader-setup && cd LanReader-setup && sudo bash install.sh'
