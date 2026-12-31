"""SPI-only edition. Display the temporary code only during active pairing."""
from pathlib import Path
import re
import signal
import time

from PIL import Image, ImageDraw, ImageFont
from dashboard import (FONT_DIR, font, inspect, local_address, request_status,
                       write_frame)

NOTICE = Path("/etc/issue.d/90-talkbox.issue")
SIZE = (480, 320)


def setup_code(status, path=NOTICE):
    if status.get('pairing') is not True:
        return ''
    try:
        text = path.read_text(encoding='ascii')
    except (OSError, UnicodeError):
        return ''
    match = re.search(r'^One-time pairing code +((?:pair-)[A-Za-z0-9_-]{24})$', text, re.M)
    return match[1] if match else ''


def render(address, status, code):
    canvas = Image.new('RGB', SIZE, '#0b1d2a')
    d = ImageDraw.Draw(canvas)
    mint, muted = '#77efc7', '#abc6d6'
    ready = bool(status)
    pairing = status.get('pairing') is True
    connected = address[0].isdigit()
    label = ('Starting' if not ready else 'Connect Ethernet' if not connected
             else 'First setup' if pairing else 'Speaking' if status.get('busy') else 'Ready')
    d.text((22, 28), 'Talkbox', font=font(26, True), fill='white', anchor='lm')
    d.text((458, 28), label, font=font(20, True), fill=mint, anchor='rm')
    d.line((22, 54, 458, 54), fill='#315064')
    d.text((22, 82), 'Open in your browser' if connected else 'Waiting for an IPv4 address',
           font=font(19, False), fill=muted, anchor='lm')
    url = 'http://' + (address if connected else 'tts.local') + ':8000'
    for pt in range(33, 18, -1):
        face = font(pt, True)
        if d.textlength(url, font=face) < 437:
            break
    d.text((21, 121), url, font=face, fill='white', anchor='lm')
    d.rounded_rectangle((18, 156, 462, 304), 14, fill='#173647')
    if pairing and code:
        d.text((240, 180), 'Setup code  •  Enter both lines together', font=font(18, False),
               fill=muted, anchor='mm')
        face = ImageFont.truetype(str(FONT_DIR / 'DejaVuSansMono-Bold.ttf'), 37)
        for y, part in [(222, code[:15]), (268, code[15:])]:
            d.text((240, y), part, font=face, fill=mint, anchor='mm')
    else:
        title = ('Starting speech service' if not ready else 'Getting setup code' if pairing
                 else 'Reading aloud' if status.get('busy') else 'Ready to read')
        d.text((240, 211), title, font=font(28, True), fill=mint, anchor='mm')
        d.text((240, 259), 'tts.local:8000', font=font(21, False), fill=muted, anchor='mm')
    return canvas


def screen():
    for node in Path('/sys/class/graphics').glob('fb[0-9]*'):
        if (node / 'name').read_text().strip() not in ('fb_ili9486', 'ili9486'):
            continue
        if 'spi0.0' not in (node / 'device').resolve().parts:
            continue
        return Path('/dev') / node.name


def stop(*_):
    raise SystemExit


def main():
    signal.signal(signal.SIGTERM, stop)
    while not (path := screen()):
        time.sleep(2)
    with path.open('r+b', buffering=0) as device:
        fd = device.fileno()
        shape = inspect(fd)
        if shape[:2] != SIZE:
            raise ValueError('Expected landscape ILI9486')
        last = None
        try:
            while True:
                status = request_status()
                data = (local_address(), status, setup_code(status))
                if data != last:
                    write_frame(fd, render(*data), shape)
                    last = data
                time.sleep(1)
        finally:
            write_frame(fd, Image.new('RGB', SIZE), shape)


if __name__ == '__main__':
    main()
