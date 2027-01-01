#!/usr/bin/env python3
"""Local fbdev status screen. The speech service does not depend on this process."""

import argparse
from functools import lru_cache
import fcntl
import json
import os
from pathlib import Path
import select
import socket
import struct
import sys
import time
import urllib.request

from PIL import Image, ImageChops, ImageDraw, ImageFont

from probe import board_mib, revision, touch_candidates

FONT_DIR = Path(__file__).resolve().parent / "fonts"
if not FONT_DIR.is_dir():
    FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")

HEALTH = "http://127.0.0.1:8000/health"
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))
EVENT = struct.Struct("@llHHi")  # struct input_event on Linux arm64


def request_status():
    try:
        with HTTP.open(HEALTH, timeout=1.0) as response:
            data = json.loads(response.read(4096))
        if isinstance(data, dict) and data.get("status") == "ok":
            return data
    except (OSError, ValueError):
        pass
    return {}


def local_address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for _, name in socket.if_nameindex():
            if name == "lo":
                continue
            try:
                req = struct.pack("256s", os.fsencode(name)[:15])
                result = fcntl.ioctl(sock, 0x8915, req)  # SIOCGIFADDR
                return socket.inet_ntoa(result[20:24])
            except OSError:
                continue
    return "No IPv4 address"


def layout(fixed, variable):
    # Parse prefixes of linux/fb.h's fb_{fix,var}_screeninfo using native ABI padding.
    name, _, length, kind, _, visual, _, _, _, stride = struct.unpack_from("@16sLIIIIHHHI", fixed)
    w, h, vw, vh, x, y, bpp, gray, *fields = struct.unpack_from("@21I", variable)
    offsets = tuple(fields[:9:3])
    lengths = tuple(fields[1:9:3])
    # fbtft drivers (fb_ili9486 and others) always set nonstd=1 on ordinary RGB565.
    nonstd = 0 if name.startswith(b"fb_") and fields[-1] == 1 else fields[-1]
    if (kind, visual, gray, nonstd) != (0, 2, 0, 0) or any(fields[2:9:3]):
        raise ValueError("Need standard packed true-colour framebuffer pixels.")
    if bpp == 16 and lengths == (5, 6, 5) and offsets in ((11, 5, 0), (0, 5, 11)):
        fmt = "RGB565" if offsets[0] == 11 else "BGR565"
    elif bpp in (24, 32) and lengths == (8, 8, 8) and offsets in ((16, 8, 0), (0, 8, 16)):
        fmt = ("BGR" if offsets[0] == 16 else "RGB") + ("A" if bpp == 32 else "")
    else:
        raise ValueError(f"Unsupported colour layout ({bpp} bpp, {offsets}, {lengths}).")
    if not (128 <= min(w, h) and max(w, h) <= 1024 and x + w <= vw and y + h <= vh):
        raise ValueError(f"Unsupported panel size {w} x {h}. Use a small dedicated display.")
    start = y * stride + x * (bpp // 8)
    row = w * (bpp // 8)
    if (x + w) * (bpp // 8) > stride or start + (h - 1) * stride + row > length:
        raise ValueError("Inconsistent framebuffer stride or memory size.")
    return w, h, fmt, start, stride, row


def inspect(fd):
    fixed, variable = bytearray(256), bytearray(256)
    fcntl.ioctl(fd, 0x4602, fixed)  # FBIOGET_FSCREENINFO
    fcntl.ioctl(fd, 0x4600, variable)  # FBIOGET_VSCREENINFO
    return layout(fixed, variable)


def pixels(image, fmt):
    if not fmt.endswith("565"):
        src = image.convert("RGBA") if fmt.endswith("A") else image
        return src.tobytes("raw", fmt)
    red, green, blue = image.split()
    if fmt == "BGR565":
        red, blue = blue, red
    # Little-endian packed 5:6:5. Use Pillow's C loops for the per-pixel work.
    low = ImageChops.add(blue.point(lambda v: v >> 3), green.point(lambda v: (v & 28) << 3))
    high = ImageChops.add(red.point(lambda v: v & 248), green.point(lambda v: v >> 5))
    return Image.merge("LA", (low, high)).tobytes()


def write_frame(fd, frame, geometry):
    _, h, fmt, start, stride, row = geometry
    raw = pixels(frame, fmt)
    if len(raw) != h * row:
        raise ValueError("Unexpected framebuffer image size.")
    step = row if stride != row else len(raw)
    for position in range(0, len(raw), step):
        count = os.pwrite(fd, raw[position:position + step], start + position // row * stride)
        if count != step:
            raise OSError("Short framebuffer write")


@lru_cache(maxsize=32)
def font(size, bold):
    suffix = "-Bold" if bold else ""
    return ImageFont.truetype(str(FONT_DIR / f"DejaVuSans{suffix}.ttf"), size)


def draw_frame(size, status, address, details, interactive, ram):
    w, h = size
    image = Image.new("RGB", size, "#101d2a")
    canvas = ImageDraw.Draw(image)
    unit = min(w / 320, h / 240)
    margin = round(18 * unit)
    active = bool(status.get("busy"))
    accent = "#ff997b" if not status else "#FCCD6F" if active else "#71e7c9"
    muted = "#a0b9d0"

    def line(y, value, scale, color, bold=False):
        text = str(value)
        pt = round(scale * unit)
        while pt > 7 and canvas.textlength(text, font=font(pt, bold)) > w - 2 * margin:
            pt -= 1
        canvas.text((margin, round(y * h)), text, fill=color, font=font(pt, bold), anchor="lm")

    line(.115, "LAN READER", 15, muted, True)
    for i, bar in enumerate((7, 17, 24, 13, 9)):
        x = w - margin - round(i * 6 * unit)
        height = round(bar * unit / 2)
        canvas.line((x, round(.115 * h) - height, x, round(.115 * h) + height),
                    fill=accent, width=max(1, round(3 * unit)))
    line(.335, "Offline" if not status else "Converting" if active else "Ready", 41, accent, True)
    if details:
        line(.565, f"{ram} MiB RAM" if ram else "Memory unknown", 24, "white", True)
        count = status.get("requests", "–")
        line(.725, f"Requests   {count}", 18, muted)
    else:
        host = address + ":8000" if address[0].isdigit() else address
        line(.565, host, 23, "white", True)
        line(.725, status.get("voice", "Checking local service…"), 17, muted)
    canvas.line((margin, round(.816 * h), w - margin, round(.816 * h)), fill="#35546c")
    footer = "Tap for address" if details else "Tap for device info"
    line(.91, footer if interactive else socket.gethostname() + ".local", 15, muted)
    return image


def pressed(data):
    for _, _, kind, code, value in EVENT.iter_unpack(data):
        if (kind == 1 and code == 0x14A and value == 1) or (kind == 3 and code == 57 and value >= 0):
            return True
    return False


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("screen")
    parser.add_argument("touch", nargs="?")
    parser.add_argument("--rotate", type=int, choices=(0, 90, 180, 270), default=0)
    parser.add_argument("--check", action="store_true", help="Validate without drawing.")
    args = parser.parse_args()
    if sys.byteorder != "little":
        raise ValueError("The dashboard requires little-endian Linux.")
    touch = None
    if args.touch:
        if args.touch not in {t["device"] for t in touch_candidates()}:
            raise ValueError("Selected input is not currently a touchscreen candidate.")
        touch = os.open(args.touch, os.O_RDONLY | os.O_NONBLOCK)
    fd = os.open(args.screen, os.O_RDWR)
    shape = inspect(fd)
    w, h, fmt = shape[:3]
    print(f"Using {args.screen}  {w}x{h} {fmt}", flush=True)
    size = (h, w) if args.rotate in (90, 270) else (w, h)
    ram = board_mib(revision())
    font(16, True)
    if args.check:
        return
    details = False
    next_poll, next_draw, debounce = 0, 0, 0
    last = None
    while True:
        now = time.monotonic()
        if now >= next_poll:
            status, address = request_status(), local_address()
            next_poll = now + 2
        if now >= next_draw or (status, address, details) != last:
            frame = draw_frame(size, status, address, details, touch is not None, ram)
            if args.rotate:
                frame = frame.rotate(-args.rotate, expand=True)
            if inspect(fd) != shape:
                raise ValueError("Display mode changed. Restarting the dashboard.")
            write_frame(fd, frame, shape)
            next_draw = now + 30
            last = (status, address, details)
        timeout = max(0, next_poll - time.monotonic())
        if touch is None:
            time.sleep(timeout)
        elif select.select([touch], [], [], timeout)[0]:
            events = os.read(touch, EVENT.size * 64)
            if not events:
                raise OSError("Touch device removed.")
            if pressed(events) and time.monotonic() > debounce:
                details = not details
                debounce = time.monotonic() + .4


if __name__ == "__main__":
    try:
        run()
    except (OSError, ValueError) as error:
        sys.exit(str(error))
