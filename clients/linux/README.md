# LanReader for Linux

This companion sends selected, copied or typed text to your Pi. Audio plays through the current Linux user's default sound device. There is no background listener, keyboard hook or clipboard polling.

## Install on the computer that will play audio

Extract the archive first. In a terminal, change to the `clients/linux` directory. On Debian, Ubuntu or Mint run

```sh
bash install.sh --with-deps
```

Run as your desktop user. Only the package installation uses sudo. If dependencies are installed already, run `bash install.sh`. Repeating this command updates the app and preserves settings.

For other distributions, install Python 3.9 or newer, Tk for Python, one audio player and a clipboard tool. Examples follow.

```sh
# Fedora
sudo dnf install python3 python3-tkinter pulseaudio-utils wl-clipboard xclip libnotify
# Arch Linux
sudo pacman -S --needed python tk libpulse wl-clipboard xclip libnotify
```

Then run `bash install.sh`. The CLI works without Tk. Playback uses the first available program in this order — `paplay`, `pw-play`, `aplay`, `ffplay`. On Wayland the GUI requires XWayland. For text selection use `wl-paste` on Wayland and `xclip` or `xsel` on X11. If you use an IP address, mDNS is optional.

## First reading

1. Launch **LanReader** from your applications menu or run `~/.local/bin/lanreader`.
2. Enter the base address, normally `http://tts.local:8000`, and the API key displayed during installation. Click **Save**. If the hostname fails, substitute the Pi's LAN IP address.
3. Type text or click **Paste** to replace the editor with your clipboard. Select a speed and press **Read** or **Ctrl+Enter** in the editor. Use **Stop** or **Esc** to cancel.
4. Use **Connection** to change the address or key. **Read** also saves current settings. If switching to a different server, replace the old key before reading.

The companion prepares short sections of long text, requesting the next section while the current one plays. Starting another reading replaces the current one. Stopping playback prevents later sections from being submitted. An already requested section can still finish on the Pi.

## Terminal and keyboard shortcuts

To set up without the desktop window, run

```sh
~/.local/bin/lanreader --configure
~/.local/bin/lanreader --test
printf '%s\n' 'This is a test.' | ~/.local/bin/lanreader --stdin --speed 1.1
```

To read highlighted text from a browser or another app, assign custom shortcuts in your desktop's **Keyboard** settings. Use the full executable path returned by `echo "$HOME/.local/bin/lanreader"`. Desktop launchers may not expand `~` or `$HOME`. Here `alex` is an example username.

| Suggested shortcut | Command |
| --- | --- |
| Ctrl+Alt+R | `/home/alex/.local/bin/lanreader --selection --notify` |
| Ctrl+Alt+C | `/home/alex/.local/bin/lanreader --clipboard --notify` |
| Ctrl+Alt+S | `/home/alex/.local/bin/lanreader --stop` |

The selection command reads the system's **primary selection**, which may differ from a visual highlight in some apps. On Wayland, primary selection support varies by compositor. If unavailable or uncertain, copy text with Ctrl+C first and run the clipboard shortcut. The app never automatically falls back from selection to clipboard. The optional `--notify` flag uses `notify-send` to display errors. On desktops supporting launcher actions, the app icon also has **Read clipboard** and **Stop reading** actions.

## Privacy and removal

Use HTTP only on a trusted LAN. Anyone able to observe its traffic may read both the text and API key. For an HTTPS reverse proxy use a certificate trusted by your system. Requests bypass proxy environment variables and refuse redirects. The app stores the key in a user-only file (`0600`) at `~/.config/lanreader/settings.json` or under `$XDG_CONFIG_HOME`. The key is stored in plain text. The companion keeps no reading history. Audio uses anonymous temporary files in the user's runtime directory or, if unavailable, in `~/.cache/lanreader`.

Run `bash install.sh --uninstall` to remove the program and launcher. Delete the saved settings file to forget the key, and remove any desktop shortcuts you assigned.
