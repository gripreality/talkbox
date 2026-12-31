#!/bin/bash
set -euo pipefail
umask 022
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
cd "$(dirname "$0")"
if [[ ${1:-} == --probe ]]; then exec python3 panel/probe.py; fi
if [[ $# != 0 || $EUID != 0 ]]; then echo "Run sudo bash install.sh or bash install.sh --probe"; exit 1; fi
python3 panel/probe.py
. /etc/os-release
if [[ $(dpkg --print-architecture) != arm64 || ${VERSION_CODENAME:-} != trixie || $(python3 -c 'import sys;print(sys.version_info[:2])') != '(3, 13)' ]] ||
    ! grep -aq 'Raspberry Pi' /proc/device-tree/model; then
    echo "This installer requires Raspberry Pi OS Lite 64-bit (Trixie, Python 3.13)." >&2
    exit 1
fi
python3 panel/probe.py --json | python3 -c '
import sys,json,shutil
p=json.load(sys.stdin)
ram=p["installed_mib"] or p["usable_mib"]
print(f"Memory estimate {ram} MiB. Using a single resident voice.")
if ram<740:sys.exit("Less than 740 MiB detected. Check the module and memory reservation.")
if shutil.disk_usage("/opt").free < 1024**3:sys.exit("Allow at least 1 GiB free on /opt for setup.")
'
base=/opt/lanreader
if [[ -e $base && ! -f $base/.managed ]]; then echo "$base already exists and is not managed by this installer"; exit 1; fi
if ! systemctl is-active --quiet lanreader.service; then
    python3 -c 'import socket; s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);s.bind(("0.0.0.0",8000))' || { echo "Port 8000 unavailable"; exit 1; }
fi
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends python3-venv avahi-daemon curl ca-certificates libgomp1 libstdc++6
install -d -m 755 "$base" "$base"/{server,server/web,panel,voice}
touch "$base/.managed"
install -d -m 700 /etc/lanreader
python3 -m venv "$base/venv"
PIP_CONFIG_FILE=/dev/null "$base/venv/bin/python" -m pip --isolated install --index-url https://pypi.org/simple --disable-pip-version-check \
  --require-hashes --only-binary=:all: --no-cache-dir -r server/requirements-arm64.txt
bash server/fetch-voice.sh "$base/voice"
install -m 644 server/*.py "$base/server/"
install -m 644 server/web/* "$base/server/web/"
install -m 644 panel/*.py panel/*.sh panel/*.md "$base/panel/"
install -m 755 server/lanreaderctl /usr/local/bin/lanreaderctl
install -m 644 server/lanreader.service /etc/systemd/system/
/usr/local/bin/lanreaderctl init
systemctl daemon-reload
systemctl enable --now avahi-daemon.service
systemctl enable lanreader.service
systemctl restart lanreader.service
echo "Loading Cori and checking audio ..."
for _ in {1..90}; do
    if /usr/local/bin/lanreaderctl status 2>/dev/null; then
        /usr/local/bin/lanreaderctl test
        echo "Open http://$(hostname -s).local:8000 or use one of these IPv4 addresses:"
        ip -4 -o addr show scope global | awk '{split($4,a,"/"); print "http://" a[1] ":8000"}'
        echo "Private access key (retrieve later with sudo lanreaderctl key):"
        /usr/local/bin/lanreaderctl key
        exit 0
    fi
    sleep 1
done
echo "Startup failed. See sudo journalctl -u lanreader -n 50" >&2
exit 1
