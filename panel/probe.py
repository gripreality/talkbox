#!/usr/bin/env python3
"""Read existing kernel metadata only. No bus transactions, GPIO, or overlay changes."""

import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil


def read(path):
    try:
        return Path(path).read_text(errors="replace").strip("\x00\n ").replace("\x00", ", ")
    except OSError:
        return ""


def driver(path):
    link = path / "driver"
    return link.resolve().name if link.is_symlink() else ""


def revision():
    # DT integers are big endian. Some firmware exposes the revision only via cpuinfo.
    try:
        data = Path("/proc/device-tree/system/linux,revision").read_bytes()
        if len(data) == 4:
            return int.from_bytes(data, "big")
    except OSError:
        pass
    match = re.search(r"^Revision\s*:\s*([0-9A-Fa-f]+)\s*$", read("/proc/cpuinfo"), re.M)
    return int(match[1], 16) if match else None


def board_mib(code):
    # New-style Raspberry Pi revision codes, memory bits 20–22.
    if code is None or not code & (1 << 23):
        return None
    exponent = (code >> 20) & 7
    return 256 << exponent if exponent <= 6 else None


def has_bit(words, bit):
    # input sysfs capability maps use space-delimited native unsigned longs, MSW first.
    fields = words.split()[::-1]
    index, offset = divmod(bit, 64 if platform.machine().endswith("64") else 32)
    return index < len(fields) and bool(int(fields[index], 16) & (1 << offset))


def touch_candidates():
    result = []
    for event in sorted(Path("/sys/class/input").glob("event[0-9]*")):
        device = event / "device"
        keys = read(device / "capabilities/key")
        axes = read(device / "capabilities/abs")
        # BTN_TOUCH with ABS_X/Y or multitouch with ABS_MT_POSITION_X/Y and tracking IDs.
        single = has_bit(keys, 0x14A) and has_bit(axes, 0) and has_bit(axes, 1)
        multi = all(has_bit(axes, bit) for bit in (53, 54, 57))
        if single or multi:
            result.append({"device": "/dev/input/" + event.name, "name": read(device / "name"),
                           "direct": has_bit(read(device / "properties"), 1)})
    return result


def report():
    memory = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d+)", read("/proc/meminfo"), re.M))
    code = revision()
    disk = shutil.disk_usage("/")
    storage = []
    for block in sorted(Path("/sys/class/block").glob("*")):
        if not re.fullmatch(r"mmcblk\d+|sd[a-z]+|nvme\d+n\d+|vd[a-z]+", block.name):
            continue
        sectors = read(block / "size")
        storage.append({"device": "/dev/" + block.name, "type": read(block / "device/type"),
                        "size_mib": int(sectors) // 2048 if sectors.isdigit() else None})
    spi = [{"device": node.name, "driver": driver(node),
            "compatible": read(node / "of_node/compatible") or read(node / "modalias")}
           for node in sorted(Path("/sys/bus/spi/devices").glob("spi*"))]
    fbs = [{"device": "/dev/" + fb.name, "name": read(fb / "name"),
            "size": read(fb / "virtual_size"), "bpp": read(fb / "bits_per_pixel"),
            "driver": driver(fb / "device")}
           for fb in sorted(Path("/sys/class/graphics").glob("fb[0-9]*"))]
    drm = [p.parent.name for p in sorted(Path("/sys/class/drm").glob("card*-*/status"))
           if read(p) == "connected"]
    try:
        os_name = platform.freedesktop_os_release()["PRETTY_NAME"]
    except (AttributeError, OSError, KeyError):
        os_name = platform.system()
    return {
        "model": read("/proc/device-tree/model") or "Unknown board",
        "revision": f"{code:x}" if code is not None else None,
        "arch": platform.machine(), "cpu_count": os.cpu_count(), "os": os_name,
        "installed_mib": board_mib(code),
        "usable_mib": int(memory["MemTotal"]) // 1024 if "MemTotal" in memory else None,
        "available_mib": int(memory["MemAvailable"]) // 1024 if "MemAvailable" in memory else None,
        "root_mib": disk.total >> 20, "free_mib": disk.free >> 20, "storage": storage,
        "spi": spi, "framebuffers": fbs, "drm_connected": drm, "touch": touch_candidates(),
        "network": sorted(p.name for p in Path("/sys/class/net").glob("*") if p.name != "lo")
    }


def describe(r):
    print(f"{r['model']}   Revision {r['revision'] or 'unknown'}")
    print(f"{r['os']}   {r['arch']}   {r['cpu_count']} logical CPUs")
    print(f"RAM (MiB)   installed {r['installed_mib'] or 'unknown'}   "
          f"Linux total {r['usable_mib']}   available now {r['available_mib']}")
    print(f"Root filesystem   {r['free_mib']} of {r['root_mib']} MiB free")
    for disk in r["storage"]:
        print(f"  {disk['device']}   {disk['type']}   {disk['size_mib']} MiB")
    print("Network interfaces  ", ", ".join(r["network"]) or "none")
    print("SPI devices")
    for item in r["spi"]:
        print("  {device}   {driver}   {compatible}".format(**item))
    if not r["spi"]:
        print("  None registered. A physically attached panel can still be present.")
    print("Connected DRM outputs  ", ", ".join(r["drm_connected"]) or "none reported")
    print("Framebuffer devices")
    for item in r["framebuffers"]:
        print("  {device}   {name}   {size}   {bpp} bpp   {driver}".format(**item))
    if not r["framebuffers"]:
        print("  None registered.")
    print("Possible touch devices")
    for item in r["touch"]:
        print("  {device}   {name}   direct={direct}".format(**item))
    if not r["touch"]:
        print("  None registered.")
    print("Use panel/README.md to match the actual display and touch controller before setup.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    data = report()
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        describe(data)
