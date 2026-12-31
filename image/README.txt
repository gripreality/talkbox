Talkbox for Raspberry Pi 4 / CM4
Connect Ethernet and power up. Open http://tts.local:8000 on a trusted LAN.
The Pi generates a new setup code on first boot. Read it on the HDMI login
screen or in TALKBOX.TXT on this partition after an orderly shutdown.
For headless provisioning create an empty TALKBOX-OFF.TXT here before
first boot. The Pi will shut down after provisioning. Read TALKBOX.TXT
on your computer, eject the disk, then boot the Pi normally to pair.
Save the device key and confirm in the browser. Keep both codes private.
Never upload a disk that has been booted. Use only unmodified release files.
Optional SSH public key configuration is in user-data before first boot.
https://github.com/gripreality/talkbox
