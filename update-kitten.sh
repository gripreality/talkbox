#!/bin/bash
# Try Kitten TTS on an installed Talkbox. Piper, the key, pairing and the current voice stay as they are.
#   sudo bash update-kitten.sh            install the small models and time them
#   sudo bash update-kitten.sh --large    also try the 40M and 80M models
#   sudo bash update-kitten.sh --remove   delete every Kitten model
set -euo pipefail
umask 022
cd "$(dirname "$0")"
base=/opt/lanreader
[[ $EUID == 0 ]] || { echo "Run sudo bash update-kitten.sh"; exit 1; }
if [[ ${1:-} != --remove ]]; then
    # Installs the engine with a backup, and restores the old version if it does not start.
    bash update.sh
    echo
fi
if [[ -x $base/venv/bin/python ]]; then
    exec $base/venv/bin/python -B kitten/setup.py "$@"
fi
exec env PYTHONPATH=$base/lib python3 -B kitten/setup.py "$@"
