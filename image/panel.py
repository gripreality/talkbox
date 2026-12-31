#!/usr/bin/env python3
"""Stage the offline dashboard for Debian 13 arm64 / CPython 3.13."""
import argparse
import hashlib
import io
from pathlib import Path
import shutil
import tarfile
import tempfile
import urllib.request
import zipfile

SOURCE = Path(__file__).resolve().parents[1] / "panel"
PILLOW = (
    "https://files.pythonhosted.org/packages/fb/3c/"
    "cd0770e96d20bfd990db024bcbd43897ff3e88da1f4782cf90ea231b1d4f/"
    "pillow-13.0.0-cp313-cp313-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl",
    "19b66ca0a4d25cc0200b381ce824c7ea090db61427315e73cfb05dbf1b35c369",
)
FONTS = (
    "https://deb.debian.org/debian/pool/main/f/fonts-dejavu/fonts-dejavu-core_2.37-8_all.deb",
    "86635b3d25b3655fc11cb3ecc3af59f0bf19643b02b94f2de48bd10253cdba12",
)


def fetch(url, digest):
    print("Fetching", url.rsplit("/", 1)[1], flush=True)
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read(8 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch for {url}")
    return io.BytesIO(data)


def pillow(target):
    # Keep the core and FreeType extensions, their dependencies and all licences.
    omit = ("PIL/_avif.", "PIL/_imagingcms.", "PIL/_imagingmath.",
            "PIL/_imagingmorph.", "PIL/_imagingtk.", "PIL/_webp.",
            "pillow.libs/libavif-", "pillow.libs/liblcms2-",
            "pillow.libs/libwebp", "pillow.libs/libsharpyuv-")
    with zipfile.ZipFile(fetch(*PILLOW)) as wheel:
        for item in wheel.infolist():
            name = item.filename
            if name.startswith(omit) and ".so" in name:
                continue
            wheel.extract(item, target)
    record = target / "pillow-13.0.0.dist-info/RECORD"
    record.write_text("".join(row for row in record.read_text().splitlines(keepends=True)
                              if (target / row.split(",", 1)[0]).is_file()))


def fonts(target):
    # A Debian package is an ar archive. Read only data.tar.xz from the pinned package.
    archive = fetch(*FONTS)
    if archive.read(8) != b"!<arch>\n":
        raise ValueError("Invalid Debian package")
    while header := archive.read(60):
        size = int(header[48:58])
        if header[:16].strip().rstrip(b"/") == b"data.tar.xz":
            break
        archive.seek(size + size % 2, io.SEEK_CUR)
    else:
        raise ValueError("Missing font archive")
    target.mkdir()
    paths = {
        "./usr/share/doc/fonts-dejavu-core/copyright": "LICENSE",
        "./usr/share/fonts/truetype/dejavu/DejaVuSans.ttf": "DejaVuSans.ttf",
        "./usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf": "DejaVuSans-Bold.ttf",
    }
    with tarfile.open(fileobj=io.BytesIO(archive.read(size)), mode="r:xz") as files:
        for name, destination in paths.items():
            with files.extractfile(name) as stream:
                (target / destination).write_bytes(stream.read())


def build(output):
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError(f"Choose a new or empty output directory: {output}")
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        panel = Path(work) / "panel"
        panel.mkdir()
        for name in ("README.md", "dashboard.py", "probe.py", "test_panel.py",
                     "install.sh", "uninstall.sh"):
            shutil.copyfile(SOURCE / name, panel / name)
        pillow(panel)
        fonts(panel / "fonts")
        panel.chmod(0o755)
        for path in panel.rglob("*"):
            path.chmod(0o755 if path.is_dir() or path.suffix == ".sh" else 0o644)
        panel.replace(output)
    print(f"Offline panel ready at {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new or empty directory for panel files")
    build(parser.parse_args().output)
