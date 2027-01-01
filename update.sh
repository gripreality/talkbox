#!/bin/bash
# Update an installed Talkbox in place. Keeps the key, pairing, voices and settings.
set -euo pipefail
umask 022
cd "$(dirname "$0")"
base=/opt/lanreader
units=/etc/systemd/system
[[ $EUID == 0 ]] || { echo "Run sudo bash update.sh"; exit 1; }
[[ -f $base/server/app.py ]] || { echo "No Talkbox found in $base."; exit 1; }

# Older versions fixed the voice in engine.py. Carry that choice over.
voice=$(sed -n 's/^NAME = "\([A-Za-z0-9_-]*\)".*/\1/p' $base/server/engine.py)
backup=$(mktemp -d /var/tmp/talkbox-before-update.XXXXXX)
saved=(opt/lanreader/server opt/lanreader/panel usr/local/bin/lanreaderctl etc/systemd/system/lanreader.service)
for f in opt/lanreader/image opt/lanreader/Clients.zip etc/systemd/system/talkbox-screen.service \
         etc/udev/rules.d/70-talkbox-touch.rules; do
    if [[ -e /$f ]]; then saved+=("$f"); fi
done
tar -C / -czf "$backup/files.tar.gz" "${saved[@]}"

restore() {
    trap - ERR
    echo "Update failed. Restoring the previous version." >&2
    tar -C / -xzf "$backup/files.tar.gz"
    systemctl daemon-reload
    systemctl restart lanreader.service || true
    if [[ -f $units/talkbox-screen.service ]]; then systemctl restart talkbox-screen.service || true; fi
    exit 1
}
trap restore ERR

install -m 644 server/*.py $base/server/
install -m 644 server/web/* $base/server/web/
install -m 755 server/lanreaderctl /usr/local/bin/lanreaderctl
install -m 644 panel/dashboard.py panel/probe.py $base/panel/
if [[ -d $base/venv ]]; then install -m 644 server/lanreader.service $units/; fi
if [[ -f $base/image/provision.py ]]; then install -m 644 image/provision.py $base/image/; fi
if [[ -f $units/talkbox-screen.service ]]; then
    install -m 644 image/first_screen.py $base/panel/
    install -m 644 image/talkbox-screen.service $units/
    if [[ -f /etc/udev/rules.d/70-talkbox-touch.rules ]]; then
        install -m 644 panel/mpi3501/70-talkbox-touch.rules /etc/udev/rules.d/
        udevadm control --reload
        udevadm trigger --settle --subsystem-match=input
    fi
fi
if [[ -f $base/Clients.zip ]]; then
    # Refresh the browser extension in the download. Keep the built Windows app.
    python3 - $base/Clients.zip clients/browser <<'PY'
import os, sys, zipfile
from pathlib import Path
target, source = Path(sys.argv[1]), Path(sys.argv[2])
new = target.with_suffix('.new')
with zipfile.ZipFile(target) as old, zipfile.ZipFile(new, 'w', zipfile.ZIP_DEFLATED) as out:
    for item in old.infolist():
        file = source / Path(item.filename).name
        fresh = item.filename.startswith('Talkbox/clients/browser/') and file.is_file()
        out.writestr(item, file.read_bytes() if fresh else old.read(item), zipfile.ZIP_DEFLATED)
new.chmod(0o644)
os.replace(new, target)
PY
fi
systemctl daemon-reload
systemctl restart lanreader.service
echo "Loading the voice ..."
ready=
for _ in {1..60}; do
    if lanreaderctl status >/dev/null 2>&1; then ready=1; break; fi
    sleep 1
done
[[ -n $ready ]]
if [[ -n $voice ]]; then lanreaderctl voice "$voice"; fi
lanreaderctl test
if [[ -f $units/talkbox-screen.service ]]; then systemctl restart talkbox-screen.service; fi
trap - ERR
lanreaderctl status
echo "Updated. Key and pairing unchanged. Previous files are in $backup."
