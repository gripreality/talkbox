#!/usr/bin/env bash
# Enable only after the correct SPI panel driver and optional touch driver are active.
set -euo pipefail
base=/opt/lanreader/panel
unit=/etc/systemd/system/lanreader-panel.service

if (( $# == 0 )); then
    /usr/bin/python3 "$(dirname "$0")/probe.py"
    printf '\nChoose a dedicated framebuffer already driven by the correct panel driver.\n'
    printf 'Usage: sudo bash %s/install.sh /dev/fbN [/dev/input/eventN]\n' "$base"
    printf 'For clockwise rotation set ROTATE=90, 180 or 270 after sudo.\n'
    exit 0
fi

[[ $EUID == 0 ]] || { echo "Run with sudo." >&2; exit 1; }
[[ -f $base/dashboard.py ]] || { echo "Install LanReader first." >&2; exit 1; }
[[ $# -le 2 && $1 =~ ^/dev/fb[0-9]+$ && -c $1 ]] ||
    { echo "Select an existing framebuffer such as /dev/fb1." >&2; exit 1; }
screen=$1
touch=${2:-}
rotation=${ROTATE:-0}
[[ $rotation =~ ^(0|90|180|270)$ ]] || { echo "Invalid rotation." >&2; exit 1; }
allow_touch=
groups=video
if [[ -n $touch ]]; then
    [[ $touch =~ ^/dev/input/event[0-9]+$ && -c $touch ]] ||
        { echo "Select the touchscreen event device listed by probe.py." >&2; exit 1; }
    groups="video input"
    allow_touch="DeviceAllow=$touch r"
fi

if [[ -d $base/PIL && -f $base/fonts/DejaVuSans.ttf && -f $base/fonts/DejaVuSans-Bold.ttf ]]; then
    echo "Checking bundled offline dashboard runtime ..."
else
    apt-get update
    apt-get install -y --no-install-recommends python3-pil fonts-dejavu-core
fi
/usr/bin/python3 -B "$base/dashboard.py" --check --rotate "$rotation" "$screen" ${touch:+"$touch"}

cat > "$unit" <<EOF
[Unit]
Description=LanReader display
After=lanreader.service
StartLimitIntervalSec=0

[Service]
Type=exec
DynamicUser=yes
SupplementaryGroups=$groups
DevicePolicy=closed
DeviceAllow=$screen rw
$allow_touch
ExecStart=/usr/bin/python3 -B $base/dashboard.py --rotate $rotation $screen $touch
Restart=on-failure
RestartSec=10
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
NoNewPrivileges=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_NETLINK
IPAddressDeny=any
IPAddressAllow=localhost
CapabilityBoundingSet=

[Install]
WantedBy=multi-user.target
EOF
chmod 0644 "$unit"
systemctl daemon-reload
systemctl enable lanreader-panel.service
systemctl restart lanreader-panel.service
sleep 2
if ! systemctl is-active --quiet lanreader-panel.service; then
    journalctl --no-pager -u lanreader-panel.service -n 15
    exit 1
fi
echo "Display enabled. To disable, run sudo bash $base/uninstall.sh"
