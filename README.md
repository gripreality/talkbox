# Talkbox · Local text-to-speech for Raspberry Pi 4 and CM4

Talkbox runs the LanReader speech server on a Raspberry Pi. Select text on a computer, send it to your Raspberry Pi and hear the result **on that computer**. One resident Piper neural voice serves the LAN. The Pi needs no speakers, desktop, GPU accelerator or Docker.

**[Download the ready-to-flash images and clients](https://github.com/gripreality/talkbox/releases/tag/v1.1.0)** · [Flashing and first connection](image/README.md) · [Build the image](image/BUILD.md)

Both images include Raspberry Pi OS Lite 64-bit, Piper, the Cori English voice, the web reader and the companion apps. Each new installation creates its own setup code and permanent device key on first boot. You can set it up offline with wired Ethernet, a DHCP router and a browser.

## After flashing: run the update

> **The v1.1.0 images are older than this repository. Update the box after its first boot.** The update adds the voice menu, more voices and other fixes. On the SPI35 image it also fixes a bug that leaves the 3.5-inch screen blank, and adds touch and the screen saver.

The box needs internet access and SSH. SSH is off by default, so [enable it before the first boot](#flash-spi35-from-windows-and-enable-ssh). Then run this on the Pi:

```sh
mkdir -p ~/talkbox-update && cd ~/talkbox-update
curl -fL https://github.com/gripreality/talkbox/archive/refs/heads/main.tar.gz | tar xz --strip-components=1 &&
sudo bash update.sh
```

**With a 3.5-inch MPI3501 (LCD35-show type) screen,** run this too:

```sh
sudo python3 -B panel/mpi3501/update.py install && sudo reboot
```

The key and pairing are kept. Installations made from the current source do not need `update.sh`.

## Which image should I flash?

| Image | Choose it when | Where to find the setup code |
| --- | --- | --- |
| [Standard](https://github.com/gripreality/talkbox/releases/download/v1.1.0/Talkbox-v1.1.0-CM4-arm64.img.zip) · [SHA256SUMS](https://github.com/gripreality/talkbox/releases/download/v1.1.0/SHA256SUMS) | You have no SPI screen or are unsure which controller you have. SPI stays disabled. | HDMI login screen, optional SSH or `TALKBOX.TXT` on the boot partition after shutdown. |
| [SPI35 **experimental**](https://github.com/gripreality/talkbox/releases/download/v1.1.0/Talkbox-v1.1.0-SPI35-CM4.img.zip) · [SHA-256](https://github.com/gripreality/talkbox/releases/download/v1.1.0/Talkbox-v1.1.0-SPI35-CM4.img.zip.sha256) | You have a 3.5-inch 480 × 320 LCD35A-style ILI9486 wired to SPI0 CE0 with GPIO 24 for D/C and GPIO 25 for reset. | The panel shows the LAN URL and code, then switches to status after pairing. Touch is disabled and the HDMI text console is suppressed. |

**[Windows walkthrough for SPI35 on CM4 eMMC with SSH recovery](#flash-spi35-from-windows-and-enable-ssh)**

**Check your panel before choosing SPI35.** XPT2046 identifies the touch controller only. A different LCD controller or pinout can leave the screen blank. Rendering passed ARM64 emulation tests. Physical compatibility is unverified. See the [SPI35 wiring and recovery guide](image/SPI35.md).

## 1. Identify the storage and flash the CM4

**CM4 Lite** boots from the carrier's microSD slot. **CM4 with eMMC** has storage soldered to the green module. A microSD socket on the carrier is common to both configurations. The socket alone tells you nothing about the installed module.

### How to tell which module you have

- **Part number** — check the box, order line or module label. For standard CM4 part numbers, the last three digits specify eMMC capacity. `000` means Lite, `008` means 8 GB, `016` means 16 GB and `032` means 32 GB. For example, `CM4102000` and `CM4102016` both have 2 GB of RAM. Only the latter has 16 GB of eMMC.
- **Visual check** — with power disconnected, orient the green module with the Raspberry Pi logo below the metal processor. Compare it to [Raspberry Pi's CM4 photograph](https://www.raspberrypi.com/documentation/computers/images/cm4.jpg). The large black chip immediately **left of the processor**, between the small Ethernet controller and the metal radio shield on wireless models, is eMMC. A Lite module leaves that footprint empty. The chip above the processor is RAM. Read the SKU or confirm in software for capacity.
- **If Linux is already running** — use the read-only commands below. For the onboard MMC interface, `MMC` indicates eMMC and `SD` indicates a removable card. The small `mmcblkNboot0` and `mmcblkNboot1` partitions are another sign of eMMC. Device numbers alone are unreliable.

```sh
lsblk -o NAME,SIZE,TYPE,MODEL,MOUNTPOINTS
for disk in /sys/block/mmcblk[0-9]*; do
  if [ -r "$disk/device/type" ]; then
    printf '%s  ' "${disk##*/}"
    cat "$disk/device/type"
  fi
done
```

If you have a **Lite** module, use a microSD reader on the PC and skip to **Choose the image**. A 16 GB or larger card is a good starting point.

### Make eMMC appear in Raspberry Pi Imager on Windows

You can confirm the drive and capacity **without writing anything**. A blank eMMC does not have to appear in File Explorer.

1. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/) and the official [Raspberry Pi Windows USB boot installer](https://github.com/raspberrypi/usbboot/releases/latest) (`rpiboot_setup.exe`). Install the included drivers and restart Windows.
2. Power off and unplug the carrier. Disconnect the display and unnecessary USB peripherals for this first test. On a compact carrier with **BOOT** beside the camera ribbon socket, set the switch to **ON** for USB programming. Follow the printed ON/OFF markings. The official CM4 IO Board instead uses a jumper across **J2 / nRPI_BOOT**.
3. Connect the carrier's **USB device / programming** port directly to the PC with a known data cable. Some carriers share this function with the USB-C **PWR** port. Confirm the port and power arrangement in the carrier manual. The official CM4 IO Board uses micro-USB **J11**. Never use the rectangular USB-A host ports or a USB-A to USB-A cable. Power the board as its manufacturer specifies.
4. From the Windows Start menu run **Raspberry Pi → rpiboot - Mass Storage Gadget**. Wait for the USB boot transfer to finish and Windows to detect a new disk. Decline prompts to initialise, format or repair any partition.
5. Open or reopen Imager. Under **Storage**, select the newly attached USB disk. To identify it, compare the results of this read-only PowerShell command before and after connecting the board. If other drives are present, disconnect them first where practical.

```powershell
Get-Disk | Select-Object Number,FriendlyName,BusType,Size,PartitionStyle
```

**If it does not appear**, disconnect power before changing the switch. If rpiboot stays at “Waiting for BCM…”, check BOOT, the data cable, programming port, power and Windows USB drivers. Try a direct PC USB port. If the transfer finishes but Windows shows no storage, check Disk Management and confirm the CM4 SKU. A Lite module has no onboard disk to export. Never initialise an unknown disk to make it visible.

See [Raspberry Pi's official Windows instructions](https://www.raspberrypi.com/documentation/computers/compute-module.html#install-rpiboot-host). Current Imager versions also offer [integrated USB boot](https://www.raspberrypi.com/documentation/computers/compute-module.html#set-rpiboot-imager) as an alternative to the standalone utility. Use one method at a time.

### Choose the image

**Writing will erase the selected disk.** Confirm the target and back up any data first.

#### Ready-to-flash image

1. Download one image and its matching checksum from the table above. Compare the ZIP’s SHA-256 using `Get-FileHash` in PowerShell or `sha256sum` on Linux. SPI35 has its own `.sha256` file. The original `SHA256SUMS` covers the standard image and client bundle.
2. In Imager choose **Use custom**, select the image ZIP or extract and select the `.img`, skip OS customisation and verify the write.
3. **Before first boot** choose the instructions for your image.
   - **SPI35 experimental** — attach the panel with power disconnected. Leave `TALKBOX-OFF.TXT` off the disk. Consider [enabling SSH with a public key](image/README.md) as a fallback if the display stays blank.
   - **Standard** — connect an HDMI monitor to see your code. For a headless installation, put an empty `TALKBOX-OFF.TXT` on **bootfs** instead. The Pi will request a clean shutdown after setup so you can retrieve `TALKBOX.TXT` with rpiboot or a card reader. See the [headless and optional SSH instructions](image/README.md) before powering on. The SPI display may remain blank.
4. Eject the disk, disconnect power and the programming cable and return **BOOT to OFF** or remove J2. Refit cooling, connect Ethernet and power up. Allow several minutes. If you used the headless method, retrieve the code after shutdown, then boot normally again.
5. For SPI35, open the displayed URL and type both lines of the code as one string, preserving case and punctuation. For the standard image, visit [http://tts.local:8000](http://tts.local:8000) or use the Pi’s IPv4 address on port 8000. On either image, enter the code beginning with `pair-`, save the device key somewhere private and choose **I saved it · Connect**. This retires the code and removes the setup instructions. Skip section 2.

#### Install from source

Choose **Raspberry Pi OS Lite (64-bit), Debian 13 Trixie**, with Python 3.13, usually under **Raspberry Pi OS (other)**. Use the [official image archive](https://downloads.raspberrypi.com/raspios_lite_arm64/images/) if Imager changes its default. Set hostname `tts`, choose a login and enable SSH in Imager. The examples use `alex`. Use wired Ethernet if possible. Set the Wi-Fi country, SSID and password for a wireless connection. Continue with section 2 after flashing.

Let Imager finish writing and verifying. Eject the drive, disconnect power and the USB programming cable, and return **BOOT to OFF** or remove J2 for normal operation. For Lite modules, insert the written card while powered down. Refit the cooling hardware, connect Ethernet and power on. Allow several minutes. If `tts.local` does not resolve, look up the IP address in your router's DHCP leases. The SPI display may remain blank until configured.

### Flash SPI35 from Windows and enable SSH

Follow this walkthrough **instead of the generic flashing steps** for a fresh CM4 with onboard eMMC. Enable SSH **before the first normal boot** so you can pair and diagnose a blank screen without reconnecting the eMMC. SPI35 suppresses the HDMI text console. Check the [LCD35A wiring](image/SPI35.md) first.

#### 1. Download and verify the experimental image

Save the [SPI35 image ZIP](https://github.com/gripreality/talkbox/releases/download/v1.1.0/Talkbox-v1.1.0-SPI35-CM4.img.zip) and [matching checksum](https://github.com/gripreality/talkbox/releases/download/v1.1.0/Talkbox-v1.1.0-SPI35-CM4.img.zip.sha256) in the same folder. Open PowerShell in that folder and run

```powershell
$image = 'Talkbox-v1.1.0-SPI35-CM4.img.zip'
$expected = ((Get-Content -Raw "$image.sha256").Trim() -split '\s+')[0]
if ((Get-FileHash $image -Algorithm SHA256).Hash -ne $expected) { throw 'Checksum mismatch. Stop and download again.' }
'Image verified'
```

Continue only if you see **Image verified**.

#### 2. Prepare your Windows SSH key

On Windows 10 or 11, run `Get-Command ssh, ssh-keygen`. If either is missing, install **OpenSSH Client** from Windows **Optional features** and reopen PowerShell. The following commands create a dedicated key and copy its public half to the clipboard. Choose a passphrase when prompted. If you already have this key pair, reuse it.

```powershell
$key = "$HOME\.ssh\talkbox_cm4"
New-Item -ItemType Directory -Force "$HOME\.ssh" | Out-Null
if (!(Test-Path $key)) { ssh-keygen -t ed25519 -f $key -C talkbox-windows }
Get-Content "$key.pub" | Set-Clipboard
```

Keep `talkbox_cm4` private on your PC. Only the single line from **`talkbox_cm4.pub`** goes on the Pi. Anyone with the matching private key and passphrase can administer this box.

#### 3. Write the eMMC and leave the board in programming mode

1. Follow [Make eMMC appear in Raspberry Pi Imager on Windows](#make-emmc-appear-in-raspberry-pi-imager-on-windows) above. On the compact carrier, set **BOOT to ON** with power disconnected, connect the USB programming port and run **rpiboot - Mass Storage Gadget**.
2. In Raspberry Pi Imager choose **Use custom** and select the verified SPI35 ZIP. If necessary, extract it and select the `.img`. Choose the eMMC disk you identified. **Writing erases that disk.** Skip OS customisation, write and let Imager verify.
3. **Keep BOOT on.** If Imager ejected the drive, disconnect power and USB, reconnect in programming mode and run rpiboot again. Open the small **bootfs** partition in Explorer. Decline all Windows prompts to format or repair other partitions. If bootfs lacks a drive letter, use Disk Management to assign one to the existing FAT partition on the confirmed eMMC disk.

#### 4. Enable SSH on bootfs before starting the Pi

In Explorer enable **File name extensions**. Open the existing `user-data` file beside `config.txt` in Notepad. Replace its contents with the block below. Then replace the entire example line beginning with `ssh-ed25519` **inside the quotes** with your public key. If copying this block replaced your clipboard, run `Get-Content "$HOME\.ssh\talkbox_cm4.pub" | Set-Clipboard` again.

```yaml
#cloud-config
hostname: tts
manage_etc_hosts: true
package_update: false
package_upgrade: false
ssh_pwauth: false
user:
  name: reader
  shell: /bin/bash
  lock_passwd: true
  sudo: "ALL=(ALL) NOPASSWD:ALL"
  ssh_authorized_keys:
    - "ssh-ed25519 REPLACE_WITH_YOUR_PUBLIC_KEY"
runcmd:
  - [systemctl, enable, --now, ssh]
```

Keep `#cloud-config` on line one, use spaces for indentation and keep `runcmd:` flush left. Save as UTF-8 without BOM. Reopen **`user-data`** and check that the placeholder is gone, the public key occupies one line and Windows did not append `.txt`. Leave `TALKBOX-OFF.TXT` absent. This setup enables key-only SSH for the `reader` account with passwordless sudo.

#### 5. Boot and test the fallback

Safely eject the disk. Disconnect power and the programming cable, switch **BOOT to OFF** (or remove J2), attach the panel aligned with pin 1 and refit cooling. Connect Ethernet to your trusted LAN, apply power and allow several minutes for first boot. Test SSH even if the screen works.

```powershell
Test-NetConnection tts.local -Port 22
ssh -i "$HOME\.ssh\talkbox_cm4" -o IdentitiesOnly=yes reader@tts.local
```

If `tts.local` fails, find `tts` in your router’s DHCP leases and substitute its IPv4 address in both commands. Confirm you are connecting to your CM4 before accepting the first host key. Enter your **local key passphrase** if prompted. There is no default Pi password.

#### 6. Pair even if the panel stays blank

At the Pi’s SSH prompt run

```sh
hostname -I
lanreaderctl status
sudo cat /etc/lanreader/setup
```

Open `http://<Pi-IPv4-address>:8000` in your Windows browser. Enter the full `pair-` code, save the permanent device key and click **I saved it · Connect**. The setup file becomes empty after confirmation. On an already paired box, `sudo lanreaderctl key` retrieves the device key. Keep both secrets out of screenshots, logs and support requests.

- **SSH works but the panel is blank** — run `cat /proc/fb`, `sudo systemctl status talkbox-screen --no-pager` and `sudo journalctl -b -u talkbox-screen -n 40 --no-pager`. See [SPI35 troubleshooting](image/SPI35.md). You can use the web reader while investigating.
- **Permission denied (publickey)** — check that you used `reader`, the correct private key and its matching public line in `user-data`.
- **Port 22 stays closed** — check DHCP, Ethernet and power, then try the Pi’s address on port 8000. Cloud-init normally applies `user-data` only on first boot. If you missed that step and have no other administrator access, a fresh flash lets you repeat it. **Reflashing erases the installation and generates new credentials.**

Once paired, skip the source installer and continue with [Listen](#3-listen).

## 2. Install from your PC (source installations only)

Clone this repository or use **Code → Download ZIP** and extract it. Open the folder containing `install.sh`. Use **one** of the following options. The computer needs OpenSSH and tar. The Pi needs internet access during installation, a correct clock, sudo and at least 1 GiB free. The scripts transfer the server, panel and maintenance files. They do not flash storage or change boot settings.

**Windows 10/11** — double-click **deploy.cmd** in the extracted folder. At the login prompt enter `alex@tts.local` with your actual username, or for example `alex@192.168.1.48`. If a Windows policy blocks scripts, use the manual commands below.

**Linux / macOS** — in the extracted folder run

```sh
bash deploy.sh alex@tts.local
```

Check the SSH host identity before accepting the first connection. You may be prompted for a password for the upload, SSH and sudo. The helpers use `~/LanReader-setup.tar.gz` and `~/LanReader-setup/` on the Pi. Re-running replaces matching setup files and retains the installed access key.

**Manual alternative** — from the folder containing the original ZIP, replace `alex` with your login and use

```sh
scp talkbox-main.zip alex@tts.local:
ssh alex@tts.local
```

Then on the Pi run

```sh
python3 -m zipfile -e talkbox-main.zip .
cd talkbox-main
bash install.sh --probe
sudo bash install.sh
```

The installer runs the probe automatically, verifies the OS, checks free space and port 8000, installs system packages, downloads hash-pinned Python wheels and the British English **Cori medium** model, and enables the service at boot. It warms up the engine and verifies a non-silent WAV through the live API. The result shows seconds generated per second of compute. Below 1× means longer passages can pause between sections.

**Save the private key and URL printed at the end.** You can disconnect the Pi from the internet after installation while keeping it on the LAN. The optional display installer also needs internet for its dependencies.

## 3. Listen

Use the browser player directly or get the [client ZIP](https://github.com/gripreality/talkbox/releases/download/v1.1.0/Talkbox-v1.1.0-Clients.zip) from the release. The public image also serves [the same ZIP](http://tts.local:8000/Clients.zip) on your LAN. Extract it and open the Talkbox folder.

Start with [http://tts.local:8000](http://tts.local:8000). If needed use the IPv4 URL printed at setup. Paste the key, choose **Connect**, enter a sentence and press **Read**. The browser or computer plays audio through its default sound device.

| Client | Quick setup |
| --- | --- |
| [Browser](clients/browser/README.md) | Any current browser can use the Pi’s page. For right-click selection in Chrome or Edge, use **Load unpacked** on the extracted `clients/browser` directory. Click the extension, enter the address and key, and allow that host. Select text and choose **Read with LanReader**. |
| [Windows](clients/windows/README.md) | On Windows 10/11 with .NET Framework 4.8, open `clients/windows/LanReader.exe` from the ZIP or build it from source with `clients/windows/build.cmd`. Paste the key and save. Close to the tray. **Ctrl+Alt+R** reads selected text, **Ctrl+Alt+C** reads the clipboard, **Ctrl+Alt+Space** pauses or resumes and **Ctrl+Alt+S** stops. Browser selection fallback may replace your clipboard. Local builds are unsigned. |
| [Linux](clients/linux/README.md) | On Debian or Ubuntu run `bash clients/linux/install.sh --with-deps` as your desktop user. Open **LanReader** and save the URL and key. Assign desktop shortcuts for `~/.local/bin/lanreader --selection`, `--clipboard` or `--stop`. Wayland selection varies by compositor. Copy first if needed. Other distributions are covered in the client guide. |

Choose whichever client you prefer. The native apps and the extension work independently. Text is sent on request in short parts. Each part returns a complete WAV. Stopping playback cancels further reading, but a request already on the Pi can finish.

## 4. Optional SPI touchscreen

**Treedix or another 3.5-inch panel that uses `LCD35-show`** - update an installed box in place, with touch, using the [MPI3501 guide](panel/mpi3501/README.md). The other instructions in this section do not apply.

**SPI35 users** already have a display service. Do not enable the separate dashboard on the same screen. Use the [SPI35 guide](image/SPI35.md) for troubleshooting. The following instructions cover the standard image and source installation.

Run `lanreaderctl probe` over SSH. Look for **installed 2048** for a 2 GiB module. The Linux total is normally smaller. The report includes storage, SPI devices, DRM outputs, framebuffers and touch candidates. It cannot identify every unconfigured SPI device.

A 3.5-inch 480 × 320 panel marked **XPT2046** identifies its touch controller. The LCD controller and GPIO wiring still need confirmation before selecting an overlay.

Follow the [panel setup guide](panel/README.md) after matching the actual controller, pins and driver to the panel and carrier. Once you have a dedicated framebuffer, the dashboard can show the IP address, service activity and hardware information. Tap to switch views when a supported touch device is configured. The installer deliberately leaves GPIO, SPI and overlays unchanged. A screen size alone does not identify the driver.

## 5. Automated Powershell Install
How to use it (Enable-TalkboxSSH.ps1)
1. Flash the CM4 using Raspberry Pi Imager.
2. Leave BOOT switched ON. If Windows ejects the drive, reconnect and run rpiboot again.
3. Download the script and open PowerShell in its folder.
4. Run:
```
Unblock-File .\Enable-TalkboxSSH.ps1
.\Enable-TalkboxSSH.ps1
```
The script automatically:
- Detects the Talkbox boot partition.
- Generates or reuses a dedicated Ed25519 SSH key.
- Backs up the original user-data.
- Enables SSH with public-key authentication.
- Verifies the updated configuration.
- Keeps your private key on your Windows PC.
Once finished, safely eject the drive, switch BOOT to OFF, connect Ethernet and power up.
Connect over SSH
```
ssh -i "$HOME\.ssh\talkbox_cm4" reader@tts.local
```
Retrieve the setup code if the display doesn't work:
```
sudo cat /etc/lanreader/setup
```


## Voices

Pick an installed voice from the menu above **Read aloud** on the web page. It applies to every client and is kept across restarts and updates. To see and add voices, run this on the Pi with internet access:

```sh
lanreaderctl voices
sudo lanreaderctl voice kristin
```

Each voice downloads once (about 63 MB) and is checked before use. This repository does not include the optional voices. Each box downloads them from their publishers. Voices carry their own dataset terms, and some, including HFC Female, are non-commercial. Read the `MODEL_CARD` in [piper-voices](https://huggingface.co/rhasspy/piper-voices) before commercial use.

### Kitten TTS (optional)

`sudo bash update-kitten.sh` updates the box, adds the [Kitten 2 Pico](https://huggingface.co/KittenML/kitten-tts-2-pico) voices beside Piper and times them on your hardware. They appear in the same menu, and the active voice does not change. Use `--remove` to delete them.

Speeds measured on a CM4, where anything below 1x pauses during playback:

| Voice | Speed |
| --- | --- |
| Piper HFC Female (medium) | 1.38x |
| Kitten 2 Pico | 1.20x |
| Kitten 2 Nano | 0.64x |
| Kitten 0.8 Nano | 0.61x |

`--all` also installs the slower models for faster boards. Kitten 2 uses eSpeak phonemes here instead of its own PyTorch front end, so some words can differ slightly from the official demo.

## Update an installed box

On the Pi, from an extracted copy of this repository, run `sudo bash update.sh`. It keeps the key, pairing, voices and settings, and restores the old version if the new one does not start. No reboot is needed.

## Operations

On the Pi over SSH:

```sh
lanreaderctl status
lanreaderctl probe
sudo lanreaderctl test
sudo lanreaderctl key
```

The separate command `sudo lanreaderctl rotate` replaces the key, restarts the service and prints the new key. Run it **only** to revoke existing client access. Update all clients afterwards. To collect a detailed hardware report, use `python3 /opt/lanreader/panel/probe.py --json`.

- **No connection** — try the Pi’s IP address from `hostname -I`. Check that the computer is on a trusted private IPv4 network, that client isolation is off and that any firewall allows TCP 8000 from the intended clients. A guest network or VLAN may block mDNS.
- **Setup failed** — check `df -h /opt`, `timedatectl`, DNS, apt, PyPI and Hugging Face connectivity. If verification fails, keep checksum checks enabled. Confirm you have Trixie arm64 and Python 3.13. Re-run the installer after correcting the failure.
- **Service failed** — use `sudo systemctl status lanreader`, `sudo journalctl -u lanreader -n 50 --no-pager` and `sudo systemctl restart lanreader`. A CM4 under sustained load needs cooling and adequate power. Use `vcgencmd get_throttled` if available.
- **Slow first playback** — run `sudo lanreaderctl test` while idle. Use one active reader at a time and try shorter selections. The engine serializes synthesis to limit memory use. Two more requests can wait. Clients can briefly compete while prefetching.
- **Remove a source installation** — from the setup directory on the Pi run `sudo bash uninstall.sh`. It removes both services and the managed `/opt/lanreader` tree. It retains `/etc/lanreader`, downloaded setup materials, system packages and Avahi. Client removal is described in each client guide.

## Trust boundary

Use only on a **trusted private LAN**. The URL uses plain HTTP. The key controls access but does not encrypt it. Someone able to intercept traffic can see the text, audio and key. Do not forward this port to the internet or send sensitive text on an untrusted network. This service accepts private, link-local and loopback IPv4 sources. That can include routed networks. Restrict access further at your firewall as needed. For encryption use a properly secured HTTPS reverse proxy with a trusted certificate. To restrict the backend to the same machine, set `BIND=127.0.0.1` in `/etc/lanreader/environment` and restart the service.

The service has no reading history or disk audio cache. It does not log submitted text or keys in normal operation. The page, health status, successful request count and voice name are public to eligible LAN clients. Each installation generates one shared key. See the client guides for how each stores it.

### Keeping credentials private

Every installation generates its own random access key. The public image also generates a temporary code. Anyone who can read it before confirmation can obtain the device key. Protect the boot disk and use a trusted network during setup. Keep setup codes, keys, SSH files, client settings, personalised images and boot partitions outside Git. Do not paste key output or unredacted setup logs into issues. If an access key is exposed, run `sudo lanreaderctl rotate` and update every client. If a setup code was exposed, confirm pairing and rotate the device key or reflash. Distribute only the original release ZIP. A copy of a booted device will include its credentials.


[HTTP API and verification](API.md) · [Software and voice credits](NOTICE.md)
