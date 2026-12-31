#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo "Run with sudo." >&2; exit 1; }
unit=/etc/systemd/system/lanreader-panel.service
if [[ -f $unit ]]; then
    systemctl disable --now lanreader-panel.service
    rm -f "$unit"
    systemctl daemon-reload
fi
