#!/usr/bin/env python3
"""LanReader desktop companion and CLI. Python 3.9+ with no pip dependencies."""

import argparse
import getpass
import http.client
import io
import json
import os
from pathlib import Path
import queue
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import wave

HOME = Path.home()
CONFIG = Path(os.getenv("XDG_CONFIG_HOME") or HOME / ".config") / "lanreader"
RUNTIME = Path(os.getenv("XDG_RUNTIME_DIR") or HOME / ".cache") / "lanreader"
DEFAULT_URL = "http://tts.local:8000"
SAMPLE = "LanReader is connected. This audio is playing on your computer."
MAX_AUDIO = 20 * 1024 * 1024


class ReaderError(Exception):
    pass


def private_directory(path):
    path.mkdir(mode=0o700, exist_ok=True, parents=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise ReaderError(f"Unsafe directory {path}")
    path.chmod(0o700)


def atomic_write(path, value):
    private_directory(path.parent)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as tmp:
        try:
            tmp.write(value)
            tmp.flush()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def settings():
    try:
        data = json.loads((CONFIG / "settings.json").read_text())
        return str(data["url"]), str(data["key"]), float(data["speed"])
    except FileNotFoundError:
        return DEFAULT_URL, "", 1.0
    except (KeyError, ValueError, TypeError) as exc:
        raise ReaderError("Invalid settings. Run lanreader --configure.") from exc


def checked(url, key, speed):
    url, key = url.strip().rstrip("/"), key.strip()
    try:
        parsed = urllib.parse.urlsplit(url)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname
                or parsed.username is not None or parsed.port == 0
                or parsed.path or parsed.query or parsed.fragment
                or any(c.isspace() for c in url) or not url.isascii()):
            raise ValueError
    except ValueError as exc:
        raise ReaderError("Enter a server address like http://tts.local:8000") from exc
    if not re.fullmatch(r"[!-~]+", key):
        raise ReaderError("Enter the API key from the Pi. Use --configure in a terminal.")
    if not 0.75 <= speed <= 1.5:
        raise ReaderError("Set speed between 0.75 and 1.5.")
    return url, key, speed


def save(url, key, speed):
    url, key, speed = checked(url, key, speed)
    atomic_write(CONFIG / "settings.json", json.dumps(dict(url=url, key=key, speed=speed)))
    return url, key, speed


def chunks(text):
    """Send the first short sentence promptly, then gather longer passages."""
    pos, limit = 0, 160
    while pos < len(text):
        window = text[pos:pos + limit]
        end = len(window)
        if pos + end < len(text):
            endings = [m.end() for m in re.finditer(r'[.?!…][”"’\x27)]*(?=\s)|\n+', window)]
            if endings:
                end = endings[-1]
            elif not text[pos + end].isspace():
                end = max((m.end() for m in re.finditer(r'\s+', window)), default=end)
        part = window[:end].strip()
        if part:
            yield part
            limit = 320
        pos += end


class NoRedirects(urllib.request.HTTPRedirectHandler):
    # Never forward text or credentials to another host.
    def redirect_request(self, *args):
        return None


def synthesize(config, part):
    url, key, speed = config
    body = json.dumps({"input": part, "speed": speed, "response_format": "wav"}).encode()
    request = urllib.request.Request(url + "/v1/audio/speech", data=body, headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + key,
    })
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirects())
    try:
        with opener.open(request, timeout=100) as response:
            if response.headers.get_content_type() != "audio/wav":
                raise ReaderError("Expected WAV audio. Check the server address.")
            audio = response.read(MAX_AUDIO + 1)
    except urllib.error.HTTPError as exc:
        exc.close()
        if exc.code in (401, 403):
            raise ReaderError("The Pi rejected the key. Check your API key.") from exc
        if exc.code == 422:
            raise ReaderError("The Pi could not read this passage. Try a shorter selection of words.") from exc
        if exc.code in (429, 503):
            raise ReaderError("The Pi is busy. Try again shortly.") from exc
        raise ReaderError(f"Server returned HTTP {exc.code}. Check the address and input.") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise ReaderError("Cannot reach the Pi. Check the network or try its IP address.") from exc
    if len(audio) > MAX_AUDIO:
        raise ReaderError("Audio response too large.")
    try:
        with wave.open(io.BytesIO(audio), "rb") as wav:
            expected = wav.getnframes() * wav.getnchannels() * wav.getsampwidth()
            if expected < 1 or expected > len(audio) or len(wav.readframes(wav.getnframes())) != expected:
                raise ReaderError("The Pi returned incomplete audio.")
    except (wave.Error, EOFError) as exc:
        raise ReaderError("The Pi returned invalid WAV audio.") from exc
    return audio


def clipboard(primary):
    if os.getenv("WAYLAND_DISPLAY"):
        if not shutil.which("wl-paste"):
            raise ReaderError("Install wl-clipboard for Wayland selections and clipboard text.")
        cmd = ["wl-paste", "--no-newline", "--type", "text"]
        if primary:
            cmd.append("--primary")
    elif shutil.which("xclip"):
        cmd = ["xclip", "-selection", "primary" if primary else "clipboard", "-out"]
    elif shutil.which("xsel"):
        cmd = ["xsel", "--primary" if primary else "--clipboard", "--output"]
    else:
        raise ReaderError("Install wl-clipboard on Wayland or xclip on X11.")
    try:
        raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=4)
        if raw.strip():
            return raw.decode("utf-8", errors="replace")
    except (subprocess.SubprocessError, OSError):
        pass
    if primary:
        raise ReaderError("No selection available. Copy text and use --clipboard.")
    raise ReaderError("Copy some text to the clipboard first.")


def player_command():
    for cmd in [["paplay"], ["pw-play"], ["aplay", "-q"],
                ["ffplay", "-nodisp", "-loglevel", "error", "-autoexit"]]:
        if shutil.which(cmd[0]):
            return cmd
    raise ReaderError("Install paplay, pw-play, aplay or ffplay for playback.")


def prefetch(config, text):
    result = queue.SimpleQueue()

    def fetch():
        try:
            result.put(synthesize(config, text))
        except Exception as exc:
            result.put(exc)

    threading.Thread(target=fetch, daemon=True).start()
    return result


def new_session():
    # A new token supersedes every earlier play command, without signalling a PID.
    token = secrets.token_hex(16)
    atomic_write(RUNTIME / "session", token)
    return token


def speak(text, config, cancelled, report, session=None):
    text = text.strip()
    if not text:
        raise ReaderError("Enter some text to read.")
    cmd = player_command()
    parts = iter(chunks(text))
    token = session or new_session()

    def stopped():
        return cancelled.is_set() or (RUNTIME / "session").read_text() != token

    if stopped():
        return "Stopped"
    pending = prefetch(config, next(parts))
    number = 0
    while not stopped():
        number += 1
        report(f"Preparing part {number}…")
        while not stopped():
            try:
                audio = pending.get(timeout=0.08)
                break
            except queue.Empty:
                continue
        if stopped():
            return "Stopped"
        if isinstance(audio, Exception):
            raise audio
        with tempfile.TemporaryFile(dir=RUNTIME) as tmp:
            tmp.write(audio)
            tmp.seek(0)
            # Anonymous file. It disappears even if this process is killed.
            with subprocess.Popen(cmd + [f"/proc/self/fd/{tmp.fileno()}"],
                                  pass_fds=(tmp.fileno(),), stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as player:
                try:
                    report(f"Reading part {number}…")
                    following = next(parts, None)
                    if following:
                        pending = prefetch(config, following)
                    while player.poll() is None:
                        if stopped():
                            return "Stopped"
                        time.sleep(0.08)
                    if player.returncode:
                        raise ReaderError(f"{cmd[0]} failed. Check the default sound output.")
                finally:
                    if player.poll() is None:
                        player.terminate()
                        try:
                            player.wait(timeout=0.6)
                        except subprocess.TimeoutExpired:
                            player.kill()
        if not following:
            return "Finished"
    return "Stopped"


def gui():
    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError as exc:
        raise ReaderError("Install python3-tk for the desktop app.") from exc
    try:
        app = tk.Tk()
    except tk.TclError as exc:
        raise ReaderError("Open in a desktop session with X11 or XWayland, or use the CLI.") from exc
    app.title("LanReader")
    app.minsize(480, 390)
    bg, paper, ink, muted, accent = "#F7F6F0", "#FFFFFF", "#172D37", "#54696D", "#007564"
    app.configure(bg=bg, padx=22, pady=18)
    app.columnconfigure(0, weight=1)
    app.rowconfigure(2, weight=1)
    style = ttk.Style()
    style.theme_use("clam")
    style.configure(".", background=bg, foreground=ink, font=("Sans", 10))
    style.configure("TButton", padding=(10, 7), borderwidth=0, background="#E4E9E4")
    style.map("TButton", background=[("active", "#CBE0DA")])
    style.configure("Read.TButton", background=accent, foreground=paper)
    style.map("Read.TButton", background=[("active", "#005646")])
    style.configure("TEntry", padding=6, fieldbackground=paper)
    url_value, key_value, speed_value = settings()
    url = tk.StringVar(value=url_value)
    key = tk.StringVar(value=key_value)
    speed = tk.StringVar(value=f"{speed_value:g}")
    events = queue.SimpleQueue()
    current = None
    closing = False
    info = tk.StringVar(value="Paste text below or press Ctrl+Enter to read." if key_value
                        else "Enter the key printed by the Pi installer, then save.")

    def status(message, error=False):
        info.set(message)
        message_label.configure(foreground="#A4382E" if error else muted)

    def store():
        try:
            rate = float(speed.get())
        except ValueError:
            status("Choose a playback speed.", True)
            return
        try:
            return save(url.get(), key.get(), rate)
        except (ReaderError, OSError) as exc:
            status(str(exc), True)

    def save_connection():
        if store():
            connection.grid_remove()
            status("Saved on this computer. Ready to read.")
            editor.focus_set()

    def toggle():
        if connection.winfo_ismapped():
            connection.grid_remove()
        else:
            connection.grid()
            key_box.focus_set()

    def halt():
        if current is not None:
            current.set()
        try:
            new_session()
        except OSError as exc:
            status(str(exc), True)
            return
        status("Stopped")

    def read(*_):
        nonlocal current
        text = editor.get("1.0", "end").strip()
        if not text:
            status("Paste some text to read.", True)
            return "break"
        config = store()
        if not config:
            connection.grid()
            return "break"
        try:
            session = new_session()
        except OSError as exc:
            status(str(exc), True)
            return "break"
        if current is not None:
            current.set()
        current = job = threading.Event()
        connection.grid_remove()

        def run():
            try:
                message = speak(text, config, job, lambda value: events.put((job, value, False, False)), session)
                events.put((job, message, False, True))
            except Exception as exc:
                events.put((job, str(exc), True, True))

        threading.Thread(target=run, daemon=True).start()
        return "break"

    def poll():
        nonlocal current
        while not events.empty():
            job, message, error, done = events.get()
            if job is current:
                status(message, error)
                if done:
                    current = None
        if closing and current is None:
            app.destroy()
        else:
            app.after(60, poll)

    def close():
        nonlocal closing
        closing = True
        if current is not None:
            current.set()
        app.withdraw()

    def paste():
        try:
            text = clipboard(False)
        except ReaderError as exc:
            status(str(exc), True)
            return
        editor.delete("1.0", "end")
        editor.insert("1.0", text)
        editor.focus_set()

    header = ttk.Frame(app)
    header.grid(row=0, column=0, sticky="ew", pady=(0, 14))
    logo = tk.PhotoImage(width=34, height=34)
    for y in range(34):
        dy = max(0, abs(y - 16.5) - 7)
        pad = round(10 - (100 - dy**2) ** .5)
        logo.put(accent, to=(pad, y, 34-pad, y+1))
    for x, h in zip((7, 12, 17, 22, 27), (3, 7, 11, 6, 3)):
        logo.put("#FFFDF5", to=(x-1, 17-h, x+2, 17+h))
    app.iconphoto(True, logo)
    ttk.Label(header, image=logo).pack(side="left", padx=(0, 10))
    ttk.Label(header, text="LanReader", font=("Sans", 18, "bold")).pack(side="left")
    ttk.Button(header, text="Connection", command=toggle).pack(side="right")
    connection = ttk.Frame(app)
    connection.grid(row=1, column=0, sticky="ew", pady=(0, 12))
    connection.columnconfigure(1, weight=1)
    ttk.Label(connection, text="Server").grid(row=0, column=0, sticky="w", padx=(0, 12))
    ttk.Entry(connection, textvariable=url).grid(row=0, column=1, sticky="ew", columnspan=2, pady=4)
    ttk.Label(connection, text="API key").grid(row=1, column=0, sticky="w", padx=(0, 12))
    key_box = ttk.Entry(connection, textvariable=key, show="•")
    key_box.grid(row=1, column=1, sticky="ew")
    ttk.Button(connection, text="Save", command=save_connection).grid(row=1, column=2, padx=(8, 0))
    if key_value:
        connection.grid_remove()
    editor = tk.Text(app, wrap="word", height=10, width=56, font=("Sans", 12),
                     padx=14, pady=12, bg=paper, fg=ink, undo=True,
                     relief="flat", highlightthickness=1, highlightbackground="#C3D9D2",
                     highlightcolor=accent, spacing2=3)
    editor.grid(row=2, column=0, sticky="nsew")
    controls = ttk.Frame(app)
    controls.grid(row=3, column=0, sticky="ew", pady=(14, 10))
    ttk.Button(controls, text="Paste", command=paste, width=6).pack(side="left")
    ttk.Label(controls, text="Speed").pack(side="left", padx=(14, 6))
    ttk.Combobox(controls, textvariable=speed, width=5, state="readonly",
                 values=("0.75", "0.9", "1", "1.1", "1.25", "1.5")).pack(side="left")
    ttk.Button(controls, text="Read", style="Read.TButton", command=read, width=7).pack(side="right")
    ttk.Button(controls, text="Stop", command=halt, width=6).pack(side="right", padx=8)
    message_label = ttk.Label(app, textvariable=info, foreground=muted, wraplength=440)
    message_label.grid(row=4, column=0, sticky="w")
    editor.bind("<Control-Return>", read)
    app.bind("<Escape>", lambda _: halt())
    app.protocol("WM_DELETE_WINDOW", close)
    (editor if key_value else key_box).focus_set()
    app.after(60, poll)
    app.mainloop()


def main():
    parser = argparse.ArgumentParser(description="Read text aloud on this Linux computer. No options opens the app.")
    group = parser.add_mutually_exclusive_group()
    for item, help_text in [
        ("configure", "save the Pi address and key interactively"),
        ("test", "play a connection test"),
        ("clipboard", "read copied text"),
        ("selection", "read the primary selection"),
        ("stdin", "read standard input until EOF"),
        ("stop", "stop the current reading for this user")]:
        group.add_argument("--" + item, action="store_true", help=help_text)
    parser.add_argument("--speed", type=float, help="override speed for one reading (0.75–1.5)")
    parser.add_argument("--notify", action="store_true", help="show CLI failures as desktop notifications")
    args = parser.parse_args()
    try:
        if args.stop:
            new_session()
        elif args.configure:
            try:
                old_url, _, speed = settings()
            except ReaderError:
                old_url, speed = DEFAULT_URL, 1.0
            url = input(f"Pi address [{old_url}] ").strip() or old_url
            save(url, getpass.getpass("API key (hidden) "), speed)
            print("Saved. Run lanreader --test to check playback.")
        elif args.stdin or args.clipboard or args.selection or args.test:
            url, key, speed = settings()
            config = checked(url, key, speed if args.speed is None else args.speed)
            text = SAMPLE if args.test else (sys.stdin.read() if args.stdin else clipboard(args.selection))
            cancel = threading.Event()
            signal.signal(signal.SIGTERM, lambda *_: cancel.set())
            speak(text, config, cancel, lambda _: None)
        else:
            gui()
    except (ReaderError, OSError, EOFError) as exc:
        print(f"LanReader — {exc}", file=sys.stderr)
        if args.notify and shutil.which("notify-send"):
            subprocess.Popen(["notify-send", "LanReader", str(exc)])
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
