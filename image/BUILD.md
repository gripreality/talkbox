# Build the Talkbox v1.1.0 image

For installation, use the [flashing and pairing guide](README.md). These steps rebuild the two release ZIPs from the [v1.1.0 source](https://github.com/gripreality/talkbox/tree/v1.1.0). The image includes the OS, speech engine, voice, optional display libraries and client downloads. A freshly written board generates its own credentials.

## 1. Prepare a Linux host

Use Bash in the root of a clean checkout. Keep the same shell throughout. A Debian 13 x86-64 machine works. Allow about 14 GiB of free space on a filesystem supporting large files. Python 3.11 or newer is required on the host. Downloads require internet access during the build. No ARM emulator, mounted disk, physical Pi or root access is needed after installing the tools.

```bash
sudo apt-get install ca-certificates curl unzip xz-utils pigz e2fsprogs mtools python3 python3-pip
set -euo pipefail
export PATH="/usr/sbin:/sbin:$PATH"
work=$(mktemp -d ../talkbox-build.XXXXXXXX)
work=$(realpath "$work")
mkdir "$work"/{tmp,wheels,voices}
printf 'Build directory: %s\n' "$work"
```

## 2. Verify the base operating system

Use the untouched **24 December 2026 Raspberry Pi OS Lite arm64** release, Debian 13 Trixie. Raspberry Pi publishes [both checksums and file sizes](https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-12-24/2026-12-24-raspios-trixie-arm64-lite.os.json). The image builder depends on this specific disk layout.

```bash
os=https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-12-24
curl -fL --retry 3 "$os/2026-12-24-raspios-trixie-arm64-lite.img.xz" -o "$work/base.img.xz"
echo "32c714792587ada27dc9fb56fce9fe6f5232705d2321635ee6866078427e8e34  $work/base.img.xz" | sha256sum -c -
xz -dk "$work/base.img.xz"
echo "69072357374f4df946173d78f7adfec745111879dabd5f0856137e4b2dc0c25b  $work/base.img" | sha256sum -c -
```

## 3. Prepare the Windows client

Choose **one** method. Both must produce the same unsigned AnyCPU `LanReader.exe` for .NET Framework 4.8. The client retains its own version 1.0.0.0.

### Compile from source

The release used Debian's `mono-mcs` 6.12.0.199+dfsg-6 and Microsoft's [reference assemblies 1.0.3](https://www.nuget.org/packages/Microsoft.NETFramework.ReferenceAssemblies.net48/1.0.3). The reference assemblies are build inputs only. Use the exact source order and options below.

```bash
sudo apt-get install mono-mcs
mcs --version
curl -fL --retry 3 -o "$work/refs.zip" \
  https://api.nuget.org/v3-flatcontainer/microsoft.netframework.referenceassemblies.net48/1.0.3/microsoft.netframework.referenceassemblies.net48.1.0.3.nupkg
echo "8a7e348538e7eb91351696911689f49e3d4f63f8bab517432bbe159b8b1104a2  $work/refs.zip" | sha256sum -c -
unzip -q "$work/refs.zip" -d "$work/refs"
(
  cd clients/windows
  mcs -nostdlib -langversion:5 -optimize+ -lib:"$work/refs/build/.NETFramework/v4.8" \
    -r:mscorlib.dll,System.dll,System.Xml.dll,System.Core.dll,System.Drawing.dll,System.Windows.Forms.dll,System.Net.Http.dll,System.Security.dll,System.Runtime.Serialization.dll,UIAutomationClient.dll,UIAutomationTypes.dll,WindowsBase.dll \
    -target:winexe -out:"$work/LanReader.exe" -win32icon:LanReader.ico LanReader.cs Reader.cs
)
```

The [Windows build script](../clients/windows/build.cmd) can produce a local client with Microsoft's compiler. Different compiler versions and build flags can change the executable hash. If it differs, use the verified release client below for the image.

### Extract the client from the release

```bash
release=https://github.com/gripreality/talkbox/releases/download/v1.1.0
curl -fL --retry 3 "$release/Talkbox-v1.1.0-Clients.zip" -o "$work/clients.zip"
unzip -p "$work/clients.zip" Talkbox/clients/windows/LanReader.exe > "$work/LanReader.exe"
```

### Check either result

```bash
echo "c8f56e48e1fb4a6241e5841cead1498fc515466809d3cf8d0a26e9f75fd81cb8  $work/LanReader.exe" | sha256sum -c -
```

## 4. Fetch the speech engine and voice

The target is **CPython 3.13 on ARM64**. The [requirements file](../server/requirements-arm64.txt) pins every wheel by version and SHA-256. Both platform tags matter for native dependencies. Download all eight wheels into a dedicated directory. The builder verifies them again and extracts them into `/opt/lanreader/lib` on the image.

```bash
python3 -m pip download --only-binary=:all: --require-hashes --no-deps \
  --platform manylinux_2_28_aarch64 --platform manylinux2014_aarch64 \
  --implementation cp --python-version 3.13 --abi cp313 --abi abi3 --abi none \
  --dest "$work/wheels" -r server/requirements-arm64.txt
bash server/fetch-voice.sh "$work/voices"
```

[The voice downloader](../server/fetch-voice.sh) checks both the neural model and its JSON configuration. [The panel builder](panel.py) downloads and checks Pillow and DejaVu Sans during the next step, even if the display will stay disabled. Stop if any input fails verification.

## 5. Assemble and check the image

```bash
python3 -B image/test_provision.py
TMPDIR="$work/tmp" python3 -Bu image/build.py \
  --base "$work/base.img" --exe "$work/LanReader.exe" \
  --wheels "$work/wheels" --voices "$work/voices" --out "$work/out"
(
  cd "$work/out"
  sha256sum -c SHA256SUMS
  unzip -t Talkbox-v1.1.0-Clients.zip
)
```

[build.py](build.py) requires a new or empty output directory. It edits copies of the boot and Linux partitions, installs the services and cloud-init files, runs a read-only ext4 check, then compares the decompressed ZIP member with the assembled raw image. It leaves four files in `$work/out`.

| File | Purpose |
| --- | --- |
| `Talkbox-v1.1.0-CM4-arm64.img.zip` | Flash this single-image archive with Raspberry Pi Imager |
| `Talkbox-v1.1.0-CM4-arm64.img` | Uncompressed copy for local inspection or flashing |
| `Talkbox-v1.1.0-Clients.zip` | Windows, Linux and browser clients, also served from the Pi |
| `SHA256SUMS` | Checksums of both ZIPs for this build |

Filesystem and archive timestamps can differ between builds. Verify each build with its own checksums. Test pairing and playback on a separately flashed copy. **Distribute only the never-booted build output.** A booted disk contains device credentials and can contain user settings.

## Source and redistribution

The [project licence](../LICENSE) and [credits](../NOTICE.md) cover the Talkbox sources and identify upstream components. The source archive and flashable image have different contents. Each bundled component retains its own terms.

- **Talkbox and LanReader** are GPL-3.0-or-later. The release tag includes the [server](../server), [client sources](../clients), [panel](../panel) and [image build and provisioning files](./).
- **Piper 1.9.3** is GPL-3.0-or-later. See the [Piper source](https://github.com/OHF-Voice/piper1-gpl/tree/v1.9.3), [wheel release](https://pypi.org/project/piper-tts/1.9.3/) and [build script](https://github.com/OHF-Voice/piper1-gpl/blob/v1.9.3/CMakeLists.txt). The script pins [eSpeak NG revision 724808c](https://github.com/espeak-ng/espeak-ng/tree/724808c5a83f9ef95fdd0db886ba7ba537ff224a) ([GPL-3.0-or-later and additional notices](https://github.com/espeak-ng/espeak-ng/blob/724808c5a83f9ef95fdd0db886ba7ba537ff224a/README.md#license-information)) and applies patches before linking the phonemizer. Preserve those patches, build instructions, data and accompanying licences with the corresponding source.
- **Cori medium** uses the unchanged [ONNX model and configuration](https://huggingface.co/rhasspy/piper-voices/tree/8d2c956a41f53fda9e69322732b123196795ab29/en/en_GB/cori/medium). The [model card](CORI.md) credits LibriVox reader Cori Samuel and NVIDIA's [Hi-Fi Multi-Speaker English TTS Dataset](https://www.openslr.org/109/), reader 92, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [Bakhturina, Lavrukhin, Ginsburg and Zhang, Interspeech 2021](https://arxiv.org/abs/2104.01497). The dataset licence describes the recordings. Review model terms separately.
- **Runtime and display** dependencies include [ONNX Runtime](https://github.com/microsoft/onnxruntime/tree/v1.32.0), [NumPy](https://numpy.org/), [Waitress](https://github.com/Pylons/waitress), the other [pinned PyPI packages](../server/requirements-arm64.txt), [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/) and [DejaVu 2.37-8](https://sources.debian.org/src/fonts-dejavu/2.37-8/). See the [panel credits and omitted modules](../panel/README.md#offline-image-credits). Licence files accompany the installed libraries and fonts.
- **Raspberry Pi OS** uses [pi-gen stage 2 at ac7da68](https://github.com/RPi-Distro/pi-gen/tree/ac7da68984dee90bee0e581a3dd2af067ec824bd). Use the [exact base package inventory](https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-12-24/2026-12-24-raspios-trixie-arm64-lite.info), [Debian source archive](https://snapshot.debian.org/), [Raspberry Pi package pool](https://archive.raspberrypi.com/debian/pool/) and per-package copyright files under `/usr/share/doc`. Check firmware and other non-free package terms individually.

When distributing binaries, preserve notices and provide access to the complete matching source, modifications and build scripts as required by each applicable licence. Keep the matching source available for the required period. These links identify upstream inputs. Archive any required source that could disappear from upstream repositories.
