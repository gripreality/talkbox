#!/bin/bash
set -euo pipefail
if [[ $EUID != 0 || ! -f /opt/lanreader/.managed ]]; then echo "Use sudo bash uninstall.sh on a managed installation."; exit 1; fi
if [[ -f /opt/lanreader/panel/uninstall.sh ]]; then bash /opt/lanreader/panel/uninstall.sh; fi
systemctl disable --now lanreader.service
rm -f /etc/systemd/system/lanreader.service /usr/local/bin/lanreaderctl
systemctl daemon-reload
rm -rf -- /opt/lanreader
echo "Removed LanReader. Kept /etc/lanreader (key and settings), Avahi and system packages."
