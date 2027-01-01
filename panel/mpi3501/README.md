# 3.5-inch MPI3501 touchscreen (Treedix and similar)

For a 320 x 480 resistive SPI panel whose instructions say to run `LCD35-show`. These use an ILI9486 display controller and XPT2046 touch. This updates an installed Talkbox on a Pi 4 or CM4 **in place**, and keeps the device key and pairing.

**Do not run the vendor's `LCD35-show` on a Talkbox.** It replaces `config.txt`, changes system files for a desktop, then reboots.

## Wiring

| Signal | BCM GPIO | Header pin |
| --- | --- | --- |
| LCD chip select | 8 (CE0) | 24 |
| Touch chip select | 7 (CE1) | 26 |
| MOSI / MISO / SCLK | 10 / 9 / 11 | 19 / 21 / 23 |
| LCD data/command | 24 | 18 |
| Reset | 25 | 22 |
| Touch interrupt | 17 | 11 |

Fit the panel with power disconnected, aligned to pin 1. The carrier must not use these pins for anything else.

The back of a matching panel reads `3.5" RPI Display`, `480*320 Pixel 16bit` and `XPT2046 Touch Controller`. Press it down until no header pins show below the socket. On a compact CM4 carrier the Ethernet jack can hold it up. Cover the jack's metal top with insulating tape, and use a 2x13 or 2x20 stacking header if the panel still cannot seat.

Confirmed working on a CM4 Rev 1.0 with a compact carrier and a Treedix panel.

## Update from Windows

From the repository folder, with SSH already enabled on the box:

```powershell
Unblock-File .\Update-TalkboxScreen.ps1
.\Update-TalkboxScreen.ps1                     # add -Target reader@<ip> if tts.local fails
ssh -i "$HOME\.ssh\talkbox_cm4" reader@tts.local sudo reboot
.\Update-TalkboxScreen.ps1 -Action check       # about two minutes later
```

Use `-Rotate 270` if the picture is upside down, and `-Action rollback` to undo. Both need a reboot.

## Update on the Pi

From a checkout of this repository: `sudo python3 -B panel/mpi3501/update.py install`, then `sudo reboot`. `check` and `rollback` work the same way.

## Use

The screen shows the address, setup code or status. Tap anywhere for device information. It returns by itself after 20 seconds, or on a second tap. No calibration is needed because position is ignored.

After five minutes without a tap or any reading, the screen goes black apart from a dim clock that moves. A tap or a new reading wakes it. To change the delay, put `SCREEN_IDLE=600` (seconds, `0` for never) in `/etc/lanreader/environment` and run `sudo systemctl restart talkbox-screen`. The backlight stays on, because most of these panels have no control for it.

`check` asks for a tap and reports whether the touch controller received it.

## If it stays white or blank

Shut down, disconnect power and check the seating first. Touch can work while a partly seated panel stays blank.

Run the check. If the LCD driver is loaded but the screen is white, check the seating and pin 1 alignment, then try a slower clock: `sudo python3 -B talkbox-screen-update/update.py install --speed 8000000` and reboot. A panel with a different controller needs a different driver.

The console stays off this panel, which also suppresses the HDMI text console. Copies of the original boot files are saved on bootfs as `config.txt.before-mpi3501` and `cmdline.txt.before-mpi3501`.
