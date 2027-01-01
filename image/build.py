#!/usr/bin/env python3
"""Build a never-booted Talkbox distribution from a verified Raspberry Pi OS disk."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

import panel

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OS_HASH = "69072357374f4df946173d78f7adfec745111879dabd5f0856137e4b2dc0c25b"
EXE_HASH = "c8f56e48e1fb4a6241e5841cead1498fc515466809d3cf8d0a26e9f75fd81cb8"
NAME = "Talkbox-v1.1.0-CM4-arm64"
MIB = 1024 * 1024
UNITS = ["lanreader-init.service", "lanreader-cleanup.path", "lanreader-poweroff.service", "lanreader.service"]
EXISTING = {"etc", "opt", "usr", "usr/local", "usr/local/bin", "etc/systemd", "etc/systemd/system"}
CLIENTS = {
    "browser": "background.js icon.svg index.html manifest.json reader.js README.md style.css",
    "linux": "install.sh lanreader.py README.md",
    "windows": "build.cmd LanReader.cs LanReader.ico Reader.cs README.md",
}


def digest(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def clients(target, exe):
    if digest(exe) != EXE_HASH:
        raise ValueError("Wrong Windows client build")
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as z:
        for subdir, names in CLIENTS.items():
            for name in names.split():
                f = ROOT / "clients" / subdir / name
                z.write(f, str(Path("Talkbox") / f.relative_to(ROOT)))
        z.write(exe, "Talkbox/clients/windows/LanReader.exe")
        z.write(ROOT / "LICENSE", "Talkbox/LICENSE")
        z.write(HERE / "README.md", "Talkbox/README.md")


def stage(root, args):
    app = root / "opt/lanreader"
    service = root / "etc/systemd/system"
    for d in [service, root / "etc/lanreader", root / "usr/local/bin",
              app / "server/web", app / "voice", app / "lib", app / "image"]:
        d.mkdir(parents=True)
    for f in UNITS + ["lanreader-cleanup.service"]:
        shutil.copyfile(HERE / f, service / f)
    shutil.copyfile(ROOT / "server/lanreaderctl", root / "usr/local/bin/lanreaderctl")
    shutil.copyfile(HERE / "provision.py", app / "image/provision.py")
    for name in ["LICENSE", "NOTICE.md", "server/requirements-arm64.txt", "image/README.md"]:
        shutil.copyfile(ROOT / name, app / Path(name).name)
    for name in ["app.py", "engine.py", "voices.py", "kitten.py", "web/index.html", "web/reader.js", "web/icon.svg", "web/style.css"]:
        shutil.copyfile(ROOT / "server" / name, app / "server" / name)
    clients(app / "Clients.zip", args.exe)
    shutil.copyfile(app / "Clients.zip", args.out / "Talkbox-v1.1.0-Clients.zip")
    panel.build(app / "panel")
    if args.voices:
        for ext in ("onnx", "onnx.json"):
            f = args.voices / ("en_GB-cori-medium." + ext)
            shutil.copyfile(f, app / "voice" / f.name)
    run("bash", ROOT / "server/fetch-voice.sh", app / "voice")
    shutil.copyfile(HERE / "CORI.md", app / "voice/MODEL_CARD")
    req = app / "requirements-arm64.txt"
    hashes = {line.split("sha256:")[1] for line in req.read_text().splitlines() if line.strip()}
    for wheel in sorted(args.wheels.glob("*.whl")):
        checksum = digest(wheel)
        if checksum in hashes:
            with ZipFile(wheel) as z:
                z.extractall(app / "lib")
            hashes.remove(checksum)
    if hashes:
        raise ValueError("Missing or unverified arm64 wheels")
    (root / "etc/hostname").write_text("tts\n")
    (root / "etc/hosts").write_text("127.0.0.1 localhost\n::1 localhost ip6-localhost ip6-loopback\n"
                                    "ff02::1 ip6-allnodes\nff02::2 ip6-allrouters\n127.0.1.1 tts\n")


def populate(work):
    for f in sorted((work / "files").rglob("*")):
        dest = f.relative_to(work / "files").as_posix()
        if dest in EXISTING:
            continue
        if '"' in dest or "\n" in dest or f.is_symlink():
            raise ValueError(dest)
        if dest in ("etc/hosts", "etc/hostname"):
            yield f"rm /{dest}"
        if f.is_dir():
            yield f'mkdir "/{dest}"'
            mode = "040700" if dest == "etc/lanreader" else "040755"
        else:
            yield f'write "files/{dest}" "/{dest}"'
            mode = "0100755" if f.suffix == ".sh" or f.name == "lanreaderctl" else "0100644"
        yield f'sif "/{dest}" mode {mode}'
    for unit in UNITS:
        yield f"symlink /etc/systemd/system/multi-user.target.wants/{unit} /etc/systemd/system/{unit}"


def disk(work, args):
    prefix = work / "prefix"
    rootfs = work / "rootfs"
    sha = hashlib.sha256()
    with args.base.open("rb") as source, prefix.open("wb") as fat, rootfs.open("wb") as linux:
        while block := source.read(MIB):
            sha.update(block)
            (fat if source.tell() <= 520 * MIB else linux).write(block)
    if sha.hexdigest() != OS_HASH:
        raise ValueError("Unexpected base disk. Use the exact untouched OS version in image/README.md.")
    (work / "commands").write_text("\n".join(populate(work)) + "\n")
    res = run("debugfs", "-w", "-f", "commands", "rootfs", cwd=work,
              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if any(not s.startswith("debugfs ") for s in res.stderr.splitlines()):
        raise ValueError(res.stderr)
    run("e2fsck", "-fn", rootfs)
    drive = str(prefix) + "@@8388608"
    cmd = run("mtype", "-i", drive, "::/cmdline.txt", stdout=subprocess.PIPE, text=True).stdout.strip()
    (work / "cmdline.txt").write_text(cmd + " ds=nocloud;i=talkbox-v11\n")
    (work / "meta-data").write_text("instance-id: talkbox-v11\n")
    for f, name in [(work / "cmdline.txt","cmdline.txt"), (work / "meta-data","meta-data"),
                    (HERE / "user-data.example","user-data"), (HERE / "README.txt","README.txt")]:
        run("mcopy", "-o", "-i", drive, f, "::/" + name)
    raw = args.out / (NAME + ".img")
    with raw.open("xb") as out:
        for part in (prefix, rootfs):
            with part.open("rb") as fh:
                shutil.copyfileobj(fh, out, 4 * MIB)
    return raw


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "exe", "wheels", "out", "voices"):
        p.add_argument("--" + name, type=Path, required=name != "voices")
    args = p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    if any(args.out.iterdir()):
        p.error("Choose an empty output directory")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        stage(work / "files", args)
        raw = disk(work, args)
    archive = raw.with_suffix(".img.zip")
    with archive.open("xb") as f:
        run("pigz", "-K", "-1", "-p", "4", "-c", raw, stdout=f)
    with ZipFile(archive) as z:
        if z.namelist() != [raw.name]:
            raise ValueError("Unexpected archive entry")
        with z.open(raw.name) as src:
            if hashlib.file_digest(src, "sha256").hexdigest() != digest(raw):
                raise ValueError("Archive verification failed")
    (args.out / "SHA256SUMS").write_text("".join(
        f"{digest(f)}  {f.name}\n" for f in sorted(args.out.glob("*.zip"))))
    print("Ready:", archive)
