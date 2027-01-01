# Talkbox v1.1.0 • offline image for Raspberry Pi 4 and CM4

This guide covers the **standard image**. For the experimental 3.5-inch GPIO display image, use the [SPI35 instructions](https://github.com/gripreality/talkbox/blob/main/image/SPI35.md).

Download **Talkbox-v1.1.0-CM4-arm64.img.zip** and **SHA256SUMS** from the [release](https://github.com/gripreality/talkbox/releases/tag/v1.1.0). GitHub’s automatically generated source archives and the client ZIP are not boot images. The device generates its own setup code and access key on first boot. No code file is distributed.

> **Update after the first boot.** The v1.1.0 image is older than the repository. Follow [After flashing: run the update](https://github.com/gripreality/talkbox#after-flashing-run-the-update). It needs SSH, which you enable before the first boot.

## Flash

1. Verify the ZIP against SHA256SUMS. On Windows run `Get-FileHash .\Talkbox-v1.1.0-CM4-arm64.img.zip -Algorithm SHA256`. On Linux use `sha256sum Talkbox-v1.1.0-CM4-arm64.img.zip`.
2. For Pi 4 or CM4 Lite, use a microSD card (8 GB or larger). For a CM4 with onboard eMMC, use the carrier’s USB programming mode and Raspberry Pi’s **rpiboot - Mass Storage Gadget**. See the [Windows and eMMC walkthrough](https://github.com/gripreality/talkbox#make-emmc-appear-in-raspberry-pi-imager-on-windows).
3. In Raspberry Pi Imager choose **Use custom** and select the single-image ZIP. If needed, extract the `.img` and select it directly. **Writing erases the target disk.** Check the drive, skip OS customisation and let Imager verify the write. Decline Windows prompts to initialise or format Linux partitions.
4. Choose a retrieval method below **before first boot**. If Imager ejected the disk, reconnect it. On eMMC use rpiboot again if necessary. The small FAT partition is named **bootfs**. Eject after any edits. Disconnect power and programming cable and return BOOT to OFF or remove the programming jumper. Connect wired Ethernet to a trusted LAN with DHCP and power up.

## Get the setup code

- **HDMI** — connect the monitor before powering on. Wait for the text login screen. Read the line beginning with **One-time pairing code**. No login is needed. A GPIO touchscreen may remain blank until configured.
- **Headless, no SSH** — before first boot, put an empty file named `TALKBOX-OFF.TXT` in the root of **bootfs**. In PowerShell, replacing E with the boot drive letter, run `New-Item -ItemType File -Path E:\TALKBOX-OFF.TXT`. The Pi consumes the flag and requests a clean shutdown after first boot setup. Allow several minutes. Confirm shutdown from the board’s activity indicator before disconnecting power. Power LEDs can remain on. Reconnect the card or use rpiboot again to open **bootfs**. Read `TALKBOX.TXT`, privately save the code, safely eject, restore normal boot mode and start the Pi. Use the **same** installation without reflashing.
- **SSH** — optional for maintenance. On **bootfs** before first boot, edit `user-data` in a plain text editor. Uncomment the four example lines at the bottom, removing only the comment markers and one following space. Replace the entire example key with your complete OpenSSH **public** key. Preserve the indentation. Never copy a private key. Then use `ssh reader@tts.local` and `sudo cat /etc/lanreader/setup`. The reader account has sudo access. No login password is set. SSH is off by default.

## Pair and listen

1. Open **http://tts.local:8000** or the Pi’s IPv4 address on port 8000. If discovery fails, check the router's DHCP leases for `tts`. First boot can take several minutes. Internet access is unnecessary.
2. Enter only the code starting with `pair-` and click **Connect**. Save the new **device key** in a password manager. Click **I saved it · Connect**. The code can be retried until a successful device-key confirmation. Confirmation disables it and triggers removal of the first-boot instructions from the FAT partition and login screen.
3. Press **Read** to hear text through the computer. Download the optional clients from the page or the GitHub release. Use the saved device key in all clients. On Windows the included unsigned `LanReader.exe` runs with .NET Framework 4.8. It retains its original client version 1.0. The Linux client can require additional packages on the desktop. Chrome and Edge can load the browser folder as an unpacked extension where permitted.

Use only on a trusted network. HTTP carries the setup code, key, text and audio unencrypted. The code is visible to anyone with local access until claimed. The key is stored under `/etc/lanreader` and can be recovered over SSH with `sudo lanreaderctl key`. Rotate with `sudo lanreaderctl rotate` if exposed, then update clients. Without SSH or a saved key, reflashing provides fresh credentials and erases local changes. Never distribute or clone a booted disk. Flash each board from the original ZIP.

## Hardware and diagnostics

Run `lanreaderctl probe`, `lanreaderctl status` or `sudo lanreaderctl test` via SSH. Check logs with `sudo journalctl -b -u lanreader-init -u lanreader -u lanreader-cleanup`. The image includes the [optional panel runtime](https://github.com/gripreality/talkbox/tree/main/panel) with Pillow and fonts. The display driver and touchscreen must match your carrier and wiring. No SPI overlay is forced. Refit cooling hardware before continuous use.

The release uses Raspberry Pi OS Lite arm64 (Debian 13 Trixie), Python 3.13, Piper 1.9.3 and the Cori medium British English voice. See [build instructions and credits](https://github.com/gripreality/talkbox/tree/v1.1.0/image/BUILD.md).
