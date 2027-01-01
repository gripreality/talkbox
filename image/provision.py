#!/usr/bin/python3
"""Provision each TalkBox on the target device. Never log credentials."""
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile


def regular(path):
    """Check only file metadata. Never follow a leaf symlink."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise RuntimeError(f"Expected a single regular file at {path}")
    return info


def directory(path, mode):
    path.mkdir(mode=mode, exist_ok=True)
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_mode & 0o022):
        raise RuntimeError(f"Unsafe directory at {path}")


def replace(path, text, public=False):
    # Atomic rename also prevents following a destination symlink. FAT ignores
    # POSIX file modes, except for the read-only bit, so use its mount mask.
    with tempfile.NamedTemporaryFile(mode="w", encoding="ascii", dir=path.parent,
                                     delete=False) as tmp:
        try:
            if public:
                os.fchmod(tmp.fileno(), 0o644)
            tmp.write(text)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def mounted_boot():
    with open("/proc/self/mounts", encoding="ascii", errors="replace") as mounts:
        return any(row.split()[1:3] == ["/boot/firmware", "vfat"] for row in mounts)


def provision(action, root=Path("/")):
    boot = root / "boot/firmware"
    settings = root / "etc/lanreader"
    issues = root / "etc/issue.d"
    marker = root / "var/lib/private/lanreader/paired"
    key = settings / "key"
    setup = settings / "setup"
    note = boot / "TALKBOX.TXT"
    issue = issues / "90-talkbox.issue"
    flag = boot / "TALKBOX-OFF.TXT"
    if root == Path("/") and not mounted_boot():
        raise RuntimeError("Mount the FAT boot partition at /boot/firmware first")
    directory(settings, 0o700)
    directory(issues, 0o755)
    old = regular(setup)
    if action == "init":
        regular(key)
        subprocess.run(["/usr/local/bin/lanreaderctl", "init"], check=True,
                       stdout=subprocess.DEVNULL)
        if not regular(key) or key.stat().st_size < 24:
            raise RuntimeError("Missing or incomplete API key")

    # A blank setup credential is durable even if the dynamic user's state
    # directory is later cleared. Leave it in place for systemd LoadCredential.
    if regular(marker) or (old and not old.st_size):
        if not old or old.st_size:
            replace(setup, "")
        note.unlink(missing_ok=True)
        issue.unlink(missing_ok=True)
        if action == "cleanup":
            # agetty redraws only idle login prompts. Never interrupt a login.
            subprocess.run(["/usr/sbin/agetty", "--reload"], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    if action == "cleanup":
        return

    first = old is None
    if first:
        code = "pair-" + secrets.token_urlsafe(18)
        replace(setup, code + "\n")
    else:
        code = setup.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"pair-[A-Za-z0-9_-]{22,80}", code):
            raise RuntimeError("Invalid setup credential")
    try:
        host = (root / "etc/hostname").read_text(encoding="ascii").strip()
    except OSError:
        host = ""
    if not re.fullmatch(r"[A-Za-z0-9-]{1,63}", host):
        host = "tts"
    instructions = (
        "\nTalkBox  |  First connection\n"
        f"Open http://{host}.local:8000/ on a computer on your trusted LAN.\n"
        f"If needed, use the box's IP address in place of {host}.local.\n"
        f"One-time pairing code    {code}\n"
        "Keep this code private. Save the permanent key when prompted.\n\n"
    )
    replace(note, instructions.replace("\n", "\r\n"))
    replace(issue, instructions, public=True)
    if first:
        request = regular(flag)
        if request and request.st_size == 0:
            flag.unlink()
            replace(root / "run/lanreader-poweroff", "")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("init", "cleanup"):
        sys.exit("Usage: provision.py init|cleanup")
    try:
        provision(sys.argv[1])
    except Exception as exc:
        # Do not journal exception data derived from credential file contents.
        sys.exit(f"TalkBox provisioning failed ({type(exc).__name__}). Check bootfs and local file permissions.")
