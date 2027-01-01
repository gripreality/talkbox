#!/usr/bin/env python3
"""Add the 3.5-inch MPI3501 SPI touchscreen to an installed Talkbox, in place.

install   configure the panel, touch and screen service (takes effect on reboot)
check     report whether the panel, touch and services are working
rollback  undo install (takes effect on reboot)

Never touches /etc/lanreader, so the device key and pairing survive.
"""
import argparse
import grp
import json
import os
from pathlib import Path
import re
import select
import struct
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
OVERLAY = "talkbox-mpi3501"
BEGIN = "# BEGIN talkbox-mpi3501"
END = "# END talkbox-mpi3501"
OFF = "#talkbox-mpi3501-off# "
TOKENS = ("fbcon=map:9", "consoleblank=0")
# Other drivers for the same pins. Two drivers cannot share SPI0 CE0/CE1.
RIVAL = re.compile(r"^\s*dtoverlay=(fbtft|ads7846|tft35a|waveshare35\w|mhs35\w*|piscreen\w*)(?=[,:\s]|$)")

PANEL = "opt/lanreader/panel"
UNIT = "etc/systemd/system/talkbox-screen.service"
RULE = "etc/udev/rules.d/70-talkbox-touch.rules"
DTBO = f"boot/firmware/overlays/{OVERLAY}.dtbo"
STATE = "var/lib/talkbox-mpi3501.json"


def source(name):
    """Find a payload file in the upload bundle or in a source checkout."""
    for folder in (HERE, HERE.parents[1] / "image", HERE.parents[1] / "panel"):
        if (folder / name).is_file():
            return (folder / name).read_text(encoding="utf-8")  # Normalises CRLF.
    raise RuntimeError(f"Missing {name}. Copy the whole update folder.")


def replace(path, data):
    """Write beside the target, sync, then rename. Boot files are never half written."""
    if isinstance(data, str):
        data = data.encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fchmod(out.fileno(), 0o644)
            os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def clean_config(text):
    """Remove our block and re-enable lines that install commented out."""
    text = re.sub(rf"\n?{re.escape(BEGIN)}\n.*?{re.escape(END)}\n", "", text, flags=re.S)
    return re.sub(rf"^{re.escape(OFF)}", "", text, flags=re.M)


def edit_config(text, rotate, speed):
    lines = clean_config(text).splitlines()
    lines = [OFF + line if RIVAL.match(line) else line for line in lines]
    return "\n".join(lines) + (
        f"\n\n{BEGIN}\n[all]\ndtparam=spi=on\n"
        f"dtoverlay={OVERLAY},rotate={rotate},speed={speed}\n{END}\n")


def edit_cmdline(text, add=(), remove=()):
    words = [w for w in text.split() if w not in remove]
    return " ".join(words + [w for w in add if w not in words]) + "\n"


def systemctl(root, *args, check=True):
    if root == Path("/"):
        return subprocess.run(["systemctl", *args], check=check).returncode
    return 0


def active(unit):
    return subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode == 0


def steady(unit):
    """Active with the same process after longer than RestartSec, so crash loops fail."""
    def pid():
        return subprocess.run(["systemctl", "show", "-P", "MainPID", unit],
                              capture_output=True, text=True).stdout.strip()
    first = pid()
    time.sleep(8)
    return first not in ("", "0") and pid() == first and active(unit)


def preflight(root):
    if not (root / PANEL / "dashboard.py").is_file():
        raise RuntimeError("No Talkbox found in /opt/lanreader. Is this the right machine?")
    for name in ("config.txt", "cmdline.txt", "overlays"):
        if not (root / "boot/firmware" / name).exists():
            raise RuntimeError(f"/boot/firmware/{name} is missing. Is the boot partition mounted?")
    if len((root / "boot/firmware/cmdline.txt").read_text().strip().splitlines()) != 1:
        raise RuntimeError("cmdline.txt should be a single line. Repair it first.")
    if root == Path("/"):
        if os.geteuid():
            raise RuntimeError("Run with sudo.")
        if not os.path.ismount("/boot/firmware"):
            raise RuntimeError("Mount the boot partition at /boot/firmware first.")
        model = Path("/proc/device-tree/model")
        name = model.read_text(errors="replace") if model.exists() else ""
        if not re.search(r"Raspberry Pi (4|400|Compute Module 4)", name):
            raise RuntimeError(f"Tested for Pi 4 and CM4 only. This is {name or 'unknown'}.")
        kernel = os.uname().release
        for module in ("fb_ili9486", "ads7846"):
            if subprocess.run(["modinfo", module], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode:
                raise RuntimeError(f"Kernel {kernel} has no {module} driver. Nothing was changed.")


def compile_overlay():
    with tempfile.TemporaryDirectory() as work:
        dts, dtbo = Path(work) / "panel.dts", Path(work) / "panel.dtbo"
        dts.write_text(source(OVERLAY + ".dts"))
        try:
            subprocess.run(["dtc", "-@", "-q", "-I", "dts", "-O", "dtb", "-o", dtbo, dts], check=True)
        except FileNotFoundError:
            raise RuntimeError("Install device-tree-compiler first. Nothing was changed.") from None
        return dtbo.read_bytes()


def runtime(root):
    """Images bundle Pillow and fonts. Source installs may need them from apt."""
    if (root / PANEL / "PIL").is_dir() or root != Path("/"):
        return
    probe = "import os,PIL; assert os.path.exists('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')"
    if subprocess.run([sys.executable, "-c", probe], stderr=subprocess.DEVNULL).returncode:
        subprocess.run(["apt-get", "install", "-y", "--no-install-recommends",
                        "python3-pil", "fonts-dejavu-core"], check=True)


def install(root, rotate, speed):
    preflight(root)
    overlay = compile_overlay()
    boot = root / "boot/firmware"
    files = {f"{PANEL}/first_screen.py": source("first_screen.py"),
             f"{PANEL}/dashboard.py": source("dashboard.py"),
             UNIT: source("talkbox-screen.service"),
             RULE: source("70-talkbox-touch.rules")}
    runtime(root)
    config, cmdline = (boot / "config.txt").read_text(), (boot / "cmdline.txt").read_text()
    state = root / STATE
    old = {n: (root / n).read_text() if (root / n).is_file() else None for n in files}
    if state.exists():  # Keep the original state, adding files new to this version.
        saved = json.loads(state.read_text())
        saved["files"] = old | saved["files"]
        replace(state, json.dumps(saved))
    else:
        replace(state, json.dumps({
            "files": old,
            "tokens": [t for t in TOKENS if t not in cmdline.split()],
            "screen": (root / "etc/systemd/system/multi-user.target.wants/talkbox-screen.service").is_symlink(),
            "panel": (root / "etc/systemd/system/multi-user.target.wants/lanreader-panel.service").is_symlink(),
        }))
        replace(boot / "config.txt.before-mpi3501", config)
        replace(boot / "cmdline.txt.before-mpi3501", cmdline)
    for name, text in files.items():
        replace(root / name, text)
    if root == Path("/"):
        subprocess.run(["udevadm", "control", "--reload"], check=False)
        subprocess.run(["udevadm", "trigger", "--settle", "--subsystem-match=input"], check=False)
    systemctl(root, "daemon-reload")
    if (root / "etc/systemd/system/lanreader-panel.service").exists():
        systemctl(root, "disable", "--now", "lanreader-panel.service")  # Same screen.
    systemctl(root, "enable", "talkbox-screen.service")
    systemctl(root, "restart", "talkbox-screen.service")
    replace(root / DTBO, overlay)
    replace(boot / "cmdline.txt", edit_cmdline(cmdline, add=TOKENS))
    replace(boot / "config.txt", edit_config(config, rotate, speed))
    os.sync()
    print("Installed. Key and pairing unchanged. Reboot to start the panel.")


def rollback(root):
    state = root / STATE
    if not state.exists():
        raise RuntimeError("Nothing to roll back.")
    if root == Path("/") and os.geteuid():
        raise RuntimeError("Run with sudo.")
    saved = json.loads(state.read_text())
    boot = root / "boot/firmware"
    replace(boot / "config.txt", clean_config((boot / "config.txt").read_text()))
    replace(boot / "cmdline.txt", edit_cmdline((boot / "cmdline.txt").read_text(), remove=saved["tokens"]))
    if not saved["screen"]:
        systemctl(root, "disable", "--now", "talkbox-screen.service", check=False)
    for name, text in saved["files"].items():
        if text is None:
            (root / name).unlink(missing_ok=True)
        else:
            replace(root / name, text)
    (root / DTBO).unlink(missing_ok=True)
    systemctl(root, "daemon-reload")
    if saved["panel"]:
        systemctl(root, "enable", "lanreader-panel.service", check=False)
    state.unlink()
    os.sync()
    print("Rolled back. Reboot to finish.")


def wait_for_tap(seconds=15):
    """Read the controller directly, so this works whatever the screen shows."""
    event = struct.Struct("@llHHi")
    with open("/dev/input/talkbox-touch", "rb", buffering=0) as device:
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if select.select([device], [], [], left)[0]:
                data = device.read(event.size * 64)
                if any((kind, code, value) == (1, 0x14A, 1)
                       for _, _, kind, code, value in event.iter_unpack(data)):
                    return True
    return False


def touch_allowed():
    """The service user is only in the video group, so root access proves nothing."""
    try:
        info = os.stat("/dev/input/talkbox-touch")
        return info.st_gid == grp.getgrnam("video").gr_gid and bool(info.st_mode & 0o040)
    except (OSError, KeyError):
        return False


def check():
    names = [p.read_text().strip() for p in Path("/sys/class/graphics").glob("fb[0-9]*/name")]
    inputs = [p.read_text().strip() for p in Path("/sys/class/input").glob("event*/device/name")]
    results = [
        ("Overlay in config.txt", f"dtoverlay={OVERLAY}," in Path("/boot/firmware/config.txt").read_text()),
        ("LCD driver loaded", "fb_ili9486" in names),
        ("Touch driver loaded", "ADS7846 Touchscreen" in inputs),
        ("Touch device link", Path("/dev/input/talkbox-touch").exists()),
        ("Screen service may read touch", touch_allowed()),
        ("Screen service", steady("talkbox-screen.service")),
        ("Speech service", active("lanreader.service")),
    ]
    if results[3][1] and sys.stdin.isatty():
        print("Tap the screen now (15 seconds)", flush=True)
        try:
            results.append(("Screen tap received", wait_for_tap()))
        except PermissionError:
            print("Run with sudo to test touch.")
    for label, good in results:
        print(f"{'ok  ' if good else 'FAIL'}  {label}")
    if all(good for _, good in results):
        print("SPI panels cannot report back, so look at the screen and tap it to confirm.")
        return 0
    print("Details: sudo dmesg | grep -iE 'ili9486|fbtft|ads7846|spi0'  and  "
          "sudo journalctl -b -u talkbox-screen -n 40")
    return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("install", "check", "rollback"))
    parser.add_argument("--rotate", type=int, choices=(90, 270), default=90, help="270 if upside down")
    parser.add_argument("--speed", type=int, default=16000000, help="LCD SPI clock in Hz")
    args = parser.parse_args()
    if not 1000000 <= args.speed <= 32000000:
        parser.error("Choose a speed from 1000000 to 32000000")
    try:
        if args.action == "install":
            install(Path("/"), args.rotate, args.speed)
        elif args.action == "rollback":
            rollback(Path("/"))
        else:
            sys.exit(check())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f"Stopped: {error}")
