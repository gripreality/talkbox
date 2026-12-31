# CM4 display and hardware report

The speech server can run with the screen disconnected. The default install leaves your boot configuration, SPI bus, GPIO assignments, touch controller and framebuffer alone.

## Identify the board and the screen

Run either command on the Pi. They also work from the extracted package before installation, using `python3 panel/probe.py`.

```bash
python3 /opt/lanreader/panel/probe.py
python3 /opt/lanreader/panel/probe.py --json
```

Installed RAM comes from the [Raspberry Pi revision code](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#new-style-revision-codes). A 2 GB CM4 should report 2048 MiB installed. The Linux total is typically smaller because the kernel and firmware reserve some RAM. Available RAM varies with the workload. If the revision is missing or unrecognised the report gives the Linux total separately. An MMC disk usually indicates eMMC on a CM4, while SD indicates removable media. Confirm the actual boot medium against the carrier and module.

A screen's diagonal does not identify its controller or pinout. The report lists devices that Linux has registered. SPI lacks a universal identification protocol. `spidev` alone means a generic SPI interface is present. Even when the screen lights up, a framebuffer entry could belong to HDMI.

1. Shut down, disconnect power and check the panel and carrier labels. Record the model, hardware revision, panel controller, touch controller, resolution, SPI chip selects and reset, interrupt and data/command pins.
2. If the screen already has a working Linux framebuffer, skip driver setup. Otherwise use the **exact** vendor instructions for Raspberry Pi OS Lite 64-bit Trixie and the carrier wiring. Before a boot configuration change, make a dated backup of `/boot/firmware/config.txt`. The local Raspberry Pi overlay descriptions are in `/boot/firmware/overlays/README`. Avoid applying an overlay based on screen size alone. The wrong GPIO assignment can conflict with the carrier's circuitry.
3. Reboot after configuring the driver and repeat the probe. Match its framebuffer name, driver and resolution to the screen. For optional diagnostics, if evtest is installed, run `sudo evtest /dev/input/eventN` **only** on a known touch candidate. Tap the screen, check for BTN_TOUCH or ABS_MT_TRACKING_ID, then press Ctrl+C.
4. Use a dedicated framebuffer free of desktop or console drawing. The dashboard requires writable Linux fbdev with standard RGB565, BGR565, RGB/BGR24 or XRGB/XBGR32 pixels and both dimensions between 128 and 1024. DRM displays with fbdev emulation may work. A raw SPI interface, a DRM-only device without fbdev emulation, or a custom userspace display library needs its own driver or adapter. Leave the dashboard disabled until the hardware is matched.

## Turn on the dashboard

For the examples below, **replace the device paths** with your own verified nodes. Running the installer with no arguments only prints the report and usage. To enable, run one of these after the main installation.

```bash
# Display only
sudo bash /opt/lanreader/panel/install.sh /dev/fb1

# Display with touch
sudo bash /opt/lanreader/panel/install.sh /dev/fb1 /dev/input/event3

# Optionally rotate the rendered image clockwise by 90, 180 or 270 degrees
sudo ROTATE=90 bash /opt/lanreader/panel/install.sh /dev/fb1 /dev/input/event3
```

The offline image includes Pillow and DejaVu fonts. The source installer fetches these dependencies with apt when they are absent. The panel installer checks the framebuffer format and the optional touch device, then enables `lanreader-panel.service`. The service runs as a separate transient system user. It requests access to the specified framebuffer and, if selected, the touchscreen. The dashboard reads local health every two seconds. It never needs the access key or submitted text.

**Ready** means the service answered. **Converting** means the engine was busy at the last poll. Brief requests may finish between polls. **Offline** means the local service is starting or unavailable. The dashboard shows the first non-loopback IPv4 address found. On a multi-interface CM4, confirm the client-facing address with `hostname -I`. Tap anywhere to switch between the address and the hardware page. The request counter counts successful API calls since the server started. One passage may use several calls.

If device numbering changes after a reboot, rerun the probe and configure the correct paths again. Re-run the panel installer after a main package upgrade to restart the dashboard with updated code. To inspect errors or turn it off, use the following commands.

```bash
journalctl -u lanreader-panel.service -n 30 --no-pager
sudo bash /opt/lanreader/panel/uninstall.sh
```

Removing the panel service leaves the speech server, system packages and vendor driver settings in place. The last screen contents may remain until another program redraws the framebuffer or the module reboots.

## Test without hardware

Run `python3 -B /opt/lanreader/panel/test_panel.py` on the offline image. For a source checkout, install Pillow and DejaVu fonts and run `python3 panel/test_panel.py` from the repository root. These tests check revision decoding, synthetic touch events, framebuffer packing, stride handling and rendering using simulated data. Only the actual panel can confirm controller wiring, device permissions, display output and touch response.

## Building the offline dashboard

On a Linux build machine with Python 3.9 or newer, run `python3 image/panel.py /tmp/pubpanel` from the repository root. Use an empty output directory outside the source tree. The build downloads two packages, checks their SHA-256 digests before extraction and prepares the full panel directory for `/opt/lanreader/panel`. The outputs target Debian 13 ARM64 with CPython 3.13. The assembled dashboard needs no Internet access.

## Offline image credits


* Pillow 13.0.0 by Jeffrey A. Clark and contributors, with its native rendering libraries. Source and release information are at https://pypi.org/project/pillow/13.0.0/. The original CPython 3.13 ARM64 wheel was `pillow-13.0.0-cp313-cp313-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl` with SHA-256 `19b66ca0a4d25cc0200b381ce824c7ea090db61427315e73cfb05dbf1b35c369`. Licences and attribution for Pillow and bundled libraries are in `pillow-13.0.0.dist-info/licenses/LICENSE`. The dashboard includes a rendering subset. It omits unused AVIF, WebP, colour management, image math, morphology and Tk extensions and their unneeded native dependencies. The wheel's RECORD entries cover the included files.
* DejaVu Sans Regular and Bold are from the Debian fonts-dejavu-core package 2.37-8. The fonts are unmodified. See `fonts/LICENSE` for copyright and usage terms.

The dashboard uses the OS Python and private copies of these packages here. This directory does not modify system Python packages.
