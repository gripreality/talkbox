#!/bin/bash
# Add the LCD35A setup display to the exact unbooted v1.1.0 release disk.
set -euo pipefail
src=$(realpath "${1:?Supply the extracted v1.1.0 .img}")
mkdir -p "${2:?Supply the output folder}"
out=$(realpath "$2")
here=$(cd "$(dirname "$0")" && pwd)
name=Talkbox-v1.1.0-SPI35-CM4.img
test ! -e "$out/$name.zip"
font=/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf
echo "6d4cf101857bbce93ccff34f7eadbba1d1fa2db66997acec0964e4b6ca564775  $src" | sha256sum -c -
echo "0d3c03d1b667192f91223660a3163325cf83132662fe4d9f7d6e596bf7a995c2  $font" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
dd if="$src" of="$name" bs=1M count=520 status=none
dd if="$src" of=rootfs bs=1M skip=520 status=none
drive="$name@@8388608"
mcopy -i "$drive" ::config.txt config.txt
mcopy -i "$drive" ::cmdline.txt cmdline.txt
cat >>config.txt <<'CONFIG'

[all]
# Talkbox LCD35A profile. ILI9486, 16-bit registers over SPI0 CE0.
dtparam=spi=on
dtoverlay=fbtft,spi0-0,ili9486,regwidth=16,reset_pin=25,dc_pin=24,rotate=90,bgr,speed=16000000
CONFIG
sed -i '1s/$/ fbcon=map:9 consoleblank=0/' cmdline.txt
mcopy -o -i "$drive" config.txt cmdline.txt ::/
cp "$here"/{first_screen.py,talkbox-screen.service} .
cp "$font" mono.ttf
cat >commands <<'CMDS'
write first_screen.py /opt/lanreader/panel/first_screen.py
write mono.ttf /opt/lanreader/panel/fonts/DejaVuSansMono-Bold.ttf
write talkbox-screen.service /etc/systemd/system/talkbox-screen.service
symlink /etc/systemd/system/multi-user.target.wants/talkbox-screen.service /etc/systemd/system/talkbox-screen.service
CMDS
while read -r action file dest; do
    if [[ $action == write ]]; then echo "sif $dest mode 0100644"; fi
done <commands >modes
cat modes >>commands
debugfs -w -f commands rootfs 2>log
if grep -v '^debugfs ' log; then exit 1; fi
e2fsck -fn rootfs
debugfs -R 'dump /opt/lanreader/panel/first_screen.py installed' rootfs
cmp installed first_screen.py
cat rootfs >>"$name"
pigz -K -1 -p 4 -c "$name" > "$out/$name.zip.part"
python3 - "$name" "$out/$name.zip.part" <<'PY'
import hashlib,sys,zipfile
with zipfile.ZipFile(sys.argv[2]) as z, open(sys.argv[1],'rb') as f:
    assert z.namelist()==[sys.argv[1]]
    with z.open(sys.argv[1]) as g:
        assert hashlib.file_digest(g,'sha256').digest()==hashlib.file_digest(f,'sha256').digest()
PY
mv "$out/$name.zip.part" "$out/$name.zip"
cd "$out"
sha256sum "$name.zip" >"$name.zip.sha256"
