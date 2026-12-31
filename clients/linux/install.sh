#!/bin/sh
# Installs for the current account. Only the optional apt step uses sudo.
set -eu
cd -- "$(dirname -- "$0")"
bin="$HOME/.local/bin/lanreader"
desktop="${XDG_DATA_HOME:-$HOME/.local/share}/applications/lanreader.desktop"
case "${1:-}" in
  --uninstall)
    rm -f -- "$bin" "$desktop"
    echo 'Removed the launcher and application. The saved connection was kept.'
    exit 0
    ;;
  --with-deps)
    command -v apt-get >/dev/null || { echo 'Use this flag on Debian or Ubuntu. See README.md for other distributions.' >&2; exit 1; }
    sudo apt-get update
    sudo apt-get install -y python3 python3-tk wl-clipboard xclip pulseaudio-utils libnotify-bin libnss-mdns
    ;;
  "") ;;
  *) echo 'Usage: bash install.sh [--with-deps | --uninstall]' >&2; exit 2 ;;
esac

py=/usr/bin/python3
if [ ! -x "$py" ]; then
  py=$(command -v python3) || { echo 'Install Python 3.9+ first.' >&2; exit 1; }
fi
"$py" - "$bin" "$desktop" <<'PY'
from pathlib import Path
import os, sys, tempfile
if sys.version_info < (3,9):
    sys.exit("Install Python 3.9 or newer.")
binary, desktop = map(Path, sys.argv[1:])
if not binary.is_absolute() or not desktop.is_absolute() or '\n' in str(binary):
    sys.exit("Expected absolute HOME and XDG_DATA_HOME paths without line breaks.")

def replace(path, text, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
        f.write(text)
        os.fchmod(f.fileno(), mode)
    os.replace(f.name, path)

source = Path("lanreader.py").read_text(encoding="utf-8")
compile(source, str(binary), "exec")
replace(binary, "#!" + sys.executable + "\n" + source.split("\n",1)[1], 0o755)
# Quote the executable twice, once for the desktop entry and once for Exec.
exe = ''.join(('\\' + c) if c in '\\"$`' else c for c in str(binary))
exe = exe.replace('\\','\\\\').replace('%','%%')
replace(desktop, f"""[Desktop Entry]
Type=Application
Name=LanReader
Comment=Read text aloud using your Raspberry Pi
Exec="{exe}"
Icon=audio-speakers
Terminal=false
Categories=Utility;Accessibility;
StartupNotify=false
Actions=Clipboard;Stop;

[Desktop Action Clipboard]
Name=Read clipboard
Exec="{exe}" --clipboard --notify

[Desktop Action Stop]
Name=Stop reading
Exec="{exe}" --stop
""", 0o644)
PY
if ! "$py" -c 'import tkinter' 2>/dev/null; then
  echo 'To use the graphical app, install Tk for Python 3. The command line works without it.'
fi
if ! (command -v paplay || command -v pw-play || command -v aplay || command -v ffplay) >/dev/null; then
  echo 'Audio playback needs paplay, pw-play, aplay or ffplay. See README.md.'
fi
echo "Open LanReader in your apps menu or run \"$bin\"."
echo "For terminal setup, run \"$bin\" --configure"
