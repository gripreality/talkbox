"""SPI panel screen. Shows the temporary code only during active pairing. Tap for device info."""
import os
from pathlib import Path
import re
import select
import signal
import time

from PIL import Image, ImageDraw, ImageFont
from dashboard import (EVENT, FONT_DIR, draw_frame, font, inspect, local_address,
                       pressed, request_status, write_frame)
from probe import board_mib, revision

NOTICE = Path("/etc/issue.d/90-talkbox.issue")
SIZE = (480, 320)
TOUCH = Path('/dev/input/talkbox-touch')  # Created by 70-talkbox-touch.rules
DETAILS_SECONDS = 20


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
        mono = FONT_DIR / 'DejaVuSansMono-Bold.ttf'
        # The standard image has no mono font. 30 pt Sans Bold fits the widest code.
        face = ImageFont.truetype(str(mono), 37) if mono.is_file() else font(30, True)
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


def open_touch(path=TOUCH):
    try:
        return os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        return None  # Display-only panels work without touch.


def tapped(touch, timeout):
    """Wait up to timeout seconds. True on a tap. Raises OSError if touch disappears."""
    if touch is None:
        time.sleep(timeout)
        return False
    if not select.select([touch], [], [], timeout)[0]:
        return False
    events = os.read(touch, EVENT.size * 64)
    if not events:
        raise OSError('Touch device removed')
    return pressed(events)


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
        touch = None
        ram = board_mib(revision())
        details_until = debounce = next_poll = 0
        try:
            while True:
                now = time.monotonic()
                if now >= next_poll:
                    touch = open_touch() if touch is None else touch
                    status = request_status()
                    address, code = local_address(), setup_code(status)
                    next_poll = now + 1
                details = now < details_until
                data = (address, status, code, details)
                if data != last:
                    frame = (draw_frame(SIZE, status, address, True, True, ram) if details
                             else render(address, status, code))
                    write_frame(fd, frame, shape)
                    last = data
                try:
                    tap = tapped(touch, max(0, next_poll - time.monotonic()))
                except OSError:
                    os.close(touch)
                    touch, tap = None, False
                now = time.monotonic()
                if tap and now >= debounce:
                    details_until = 0 if now < details_until else now + DETAILS_SECONDS
                    debounce = now + .4
        finally:
            write_frame(fd, Image.new('RGB', SIZE), shape)


if __name__ == '__main__':
    main()
