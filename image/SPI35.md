# Talkbox SPI35 edition for Pi 4 and CM4

This experimental image adds an automatic first-boot screen to the [Talkbox v1.1.0 image](https://github.com/gripreality/talkbox/releases/tag/v1.1.0). Use it only with a matching GPIO display. The standard v1.1.0 download leaves SPI disabled.

> **Update required.** The v1.1.0 SPI35 image has a bug that leaves the screen blank, and it has no touch. Enable SSH before the first boot, then follow [After flashing: run the update](https://github.com/gripreality/talkbox#after-flashing-run-the-update), including the screen step.

## Check the hardware

The intended panel is a 3.5-inch 480 × 320 LCD35A-style board with an ILI9486 and a 16-bit register interface over SPI0 CE0. The XPT2046 marking identifies the touch controller only. Some lookalike boards use different wiring. This build assumes the standard 40-pin Raspberry Pi layout and no competing peripherals.

| Display signal | BCM GPIO | Header pin |
| --- | --- | --- |
| CE0 | 8 | 24 |
| MOSI | 10 | 19 |
| SCLK | 11 | 23 |
| D/C | 24 | 18 |
| Reset | 25 | 22 |

With the carrier powered off, connect the display aligned to pin 1. If the panel has a backlight switch, set it to ON. No touch input is needed or enabled.

## Flash and pair

1. Download [the SPI35 ZIP](https://github.com/gripreality/talkbox/releases/download/v1.1.0/Talkbox-v1.1.0-SPI35-CM4.img.zip) and compare its SHA-256 with [the SPI35 checksum](https://github.com/gripreality/talkbox/releases/download/v1.1.0/Talkbox-v1.1.0-SPI35-CM4.img.zip.sha256). Use `Get-FileHash .\Talkbox-v1.1.0-SPI35-CM4.img.zip` in PowerShell.
2. Use [rpiboot for eMMC on Windows](https://github.com/gripreality/talkbox#make-emmc-appear-in-raspberry-pi-imager-on-windows) or a card reader for Lite. In Raspberry Pi Imager choose **Use custom**, select the SPI35 ZIP or extract and select the .img. **Writing erases the selected disk.** Skip OS customisation and verify the write. Leave TALKBOX-OFF.TXT absent. For optional SSH follow the [public-key instructions](https://github.com/gripreality/talkbox/blob/v1.1.0/image/README.md) before booting.
3. Eject the drive, disconnect power and USB programming cable, return BOOT to OFF, connect Ethernet to a trusted LAN with DHCP, then power up. Allow several minutes. The screen updates when an address becomes available.
4. On your computer open the displayed URL. Enter the full setup code including `pair-` as one continuous case-sensitive string. Keep all punctuation and omit the line break. Save the returned device key privately and choose **I saved it · Connect**. The screen switches to the address and service status. The permanent key is never displayed on the panel.

The code is visible to anyone nearby until you confirm. HTTP is unencrypted. Never share a booted disk. There is no need for HDMI or another eMMC session if the panel matches.

## Troubleshooting

- **Blank or white screen** — check orientation, power, backlight and controller compatibility. Try http://tts.local:8000 to check whether speech is up. If SSH is enabled, run `cat /proc/fb`, `lanreaderctl probe`, `sudo systemctl status talkbox-screen` and `sudo journalctl -b -u talkbox-screen`. Expected framebuffer name is fb_ili9486, size 480 × 320. Retrieve the pending code privately via `sudo cat /etc/lanreader/setup` if needed. Without SSH, the original bootfs TALKBOX.TXT fallback still works after a clean shutdown.
- **Upside down** — change `rotate=90` to `rotate=270` on the fbtft line in bootfs/config.txt and reboot.
- **Console** — this edition adds `fbcon=map:9 consoleblank=0` to keep console messages off the panel. For normal HDMI console operation remove those two options from the single line in bootfs/cmdline.txt and remove the SPI35 additions at the end of bootfs/config.txt. Do not enable the separate dashboard service on this same screen.

## Rebuild locally

On Debian with Python 3.11+, e2fsprogs, mtools, pigz and fonts-dejavu-mono, extract the original v1.1.0 raw image. Allow 8 GB of temporary space. Keep the files from this directory together. Run the following in Bash with /usr/sbin on PATH.

```sh
bash build-spi.sh /path/to/Talkbox-v1.1.0-CM4-arm64.img ./output
```

The builder checks the untouched source disk and DejaVu Sans Mono Bold hashes. It uses the OS fbtft overlay, existing Pillow libraries, Talkbox dashboard functions and existing DejaVu license. The new service runs as a temporary system user with video group access. It reads the login notice only while the local API reports pairing enabled. It has no access to the stored device key. Source is GPL-3.0-or-later. See the [base build notes and credits](https://github.com/gripreality/talkbox/blob/v1.1.0/image/BUILD.md).

Rendering and code retirement logic were tested on the host and under ARM64 emulation. The carrier, LCD controller, GPIO wiring and physical first boot remain unverified.
