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
3. Reboot after configuring the driver and repeat the probe. Match its framebuffer name, driver and resolution to the screen. To confirm which event device belongs to the touchscreen, run `sudo apt install evtest` and then `sudo evtest /dev/input/eventN` **only** on a known touch candidate. Tap the screen, check for BTN_TOUCH or ABS_MT_TRACKING_ID, then press Ctrl+C.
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

The installer uses apt to get Pillow and DejaVu fonts, checks the framebuffer format and the optional touch device, then enables `lanreader-panel.service`. The service runs as a separate transient system user. It requests access to the specified framebuffer and, if selected, the touchscreen. The dashboard reads local health every two seconds. It never needs the access key or submitted text.

**Ready** means the service answered. **Converting** means the engine was busy at the last poll. Brief requests may finish between polls. **Offline** means the local service is starting or unavailable. The dashboard shows the first non-loopback IPv4 address found. On a multi-interface CM4, confirm the client-facing address with `hostname -I`. Tap anywhere to switch between the address and the hardware page. The request counter counts successful API calls since the server started. One passage may use several calls.

If device numbering changes after a reboot, rerun the probe and configure the correct paths again. Re-run the panel installer after a main package upgrade to restart the dashboard with updated code. To inspect errors or turn it off, use the following commands.

```bash
journalctl -u lanreader-panel.service -n 30 --no-pager
sudo bash /opt/lanreader/panel/uninstall.sh
```

Removing the panel service leaves the speech server, system packages and vendor driver settings in place. The last screen contents may remain until another program redraws the framebuffer or the module reboots.

## Test without hardware

With Pillow and DejaVu fonts installed, run `python3 panel/test_panel.py` from the package root. These tests check revision decoding, synthetic touch events, framebuffer packing, stride handling and rendering using simulated data. Only the actual panel can confirm controller wiring, device permissions, display output and touch response.
