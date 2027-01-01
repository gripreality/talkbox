"""LAN-only HTTP service. No user text or key in request URLs or logs."""
import hmac
import ipaddress
import json
import logging
import os
import threading
from http import HTTPStatus
from pathlib import Path

from engine import Engine
from voices import DEFAULT, installed, kitten_parts, label

ROOT = Path(__file__).resolve().parent
NETWORKS = tuple(map(ipaddress.ip_network, (
    "127.0.0.0/8", "10.0.0.0/8", "192.168.0.0/16", "172.16.0.0/12", "169.254.0.0/16"
)))
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/style.css": ("style.css", "text/css"),
          "/reader.js": ("reader.js", "application/javascript"),
          "/icon.svg": ("icon.svg", "image/svg+xml")}


def saved_voice(state):
    """The last chosen voice, if it is still installed."""
    try:
        name = (Path(state) / "voice").read_text(encoding="ascii").strip() if state else ""
    except (OSError, UnicodeError):
        name = ""
    return name if name in installed() else DEFAULT


def load(name):
    if kitten_parts(name):
        from kitten import KittenEngine
        engine = KittenEngine(name)
    else:
        engine = Engine(name)
    engine.render("Ready.", 1)
    return engine


class Application:
    def __init__(self, engine, key, setup="", state=None):
        if len(key) < 24 or not key.isascii():
            raise RuntimeError("Missing or invalid key")
        self.auth = ("Bearer " + key).encode("ascii")
        self.pair_lock = threading.Lock()
        self.paired = Path(state) / "paired" if state else None
        self.setup_auth = None
        if setup and self.paired and not self.paired.exists():
            if not setup.startswith("pair-") or len(setup) < 26 or not setup.isascii():
                raise RuntimeError("Invalid setup credential")
            self.setup_auth = ("Bearer " + setup).encode("ascii")
        self.state = Path(state) if state else None
        self.engine = engine
        self.load = load
        self.requests = 0
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(3)
        self.web = {path: ((ROOT / "web" / name).read_bytes(), mime)
                    for path, (name, mime) in ASSETS.items()}

        clients = ROOT.parent / "Clients.zip"
        if clients.is_file():
            self.web["/Clients.zip"] = (clients.read_bytes(), "application/zip")

    def confirm(self):
        # Only a client that retained the device key can finish pairing.
        # The path unit removes the temporary credentials on disk.
        with self.pair_lock:
            if not self.setup_auth:
                return
            self.paired.touch(mode=0o600, exist_ok=True)
            self.setup_auth = None
            fd = os.open(self.paired.parent, os.O_DIRECTORY | os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)

    @property
    def voice(self):
        return self.engine.name if self.engine else DEFAULT

    def select(self, name):
        """Load a voice, then swap. The old voice stays if loading fails."""
        if name != self.voice:
            self.engine = self.load(name)
        if self.state:
            temporary = self.state / "voice.new"
            temporary.write_text(name + "\n", encoding="ascii")
            os.replace(temporary, self.state / "voice")

    def change(self, name, reply, error):
        if not isinstance(name, str) or name not in installed():
            return error(400, "That voice is not installed")
        if not self.lock.acquire(timeout=60):
            return error(503, "Reader busy. Try again shortly.")
        try:
            self.select(name)
        except Exception as exc:
            logging.error("Voice change failed (%s)", type(exc).__name__)
            return error(500, "Could not load that voice")
        finally:
            self.lock.release()
        return reply(200, {"voice": self.voice})

    def __call__(self, env, start):
        def reply(code, data, mime="application/json"):
            if isinstance(data, dict):
                data = json.dumps(data).encode()
            headers = [("Content-Type", mime), ("Content-Length", str(len(data))),
                       ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                       ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY"),
                       ("Content-Security-Policy", "default-src 'self'; media-src 'self' blob:; "
                        "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")]
            start(f"{code} {HTTPStatus(code).phrase}", headers)
            return [data]

        def error(code, message):
            return reply(code, {"error": message})

        if not any(ipaddress.ip_address(env["REMOTE_ADDR"]) in n for n in NETWORKS):
            return error(403, "Private IPv4 clients only")
        path = env["PATH_INFO"]
        if path == "/pair" and env["REQUEST_METHOD"] == "POST":
            header = env.get("HTTP_AUTHORIZATION", "").encode()
            with self.pair_lock:
                if self.setup_auth and hmac.compare_digest(header, self.setup_auth):
                    return reply(200, {"setup_key": self.auth[7:].decode("ascii")})
            return error(401, "Invalid or already used setup code")
        if env["REQUEST_METHOD"] == "GET":
            if path in self.web:
                return reply(200, *self.web[path])
            if path == "/health":
                return reply(200, dict(status="ok", voice=self.voice, requests=self.requests,
                                        busy=self.lock.locked(), pairing=bool(self.setup_auth),
                                        clients="/Clients.zip" in self.web))
            if path == "/voices":
                names = installed()
                return reply(200, {"voices": names, "current": self.voice,
                                   "labels": {n: label(n) for n in names}})
            if path == "/session":
                if hmac.compare_digest(env.get("HTTP_AUTHORIZATION", "").encode(), self.auth):
                    self.confirm()
                    return reply(200, {"voice": self.voice})
                return error(401, "Check the access key")
        if path not in ("/v1/audio/speech", "/voice"):
            return error(404, "Not found")
        if env["REQUEST_METHOD"] != "POST":
            return error(405, "POST required")
        if not hmac.compare_digest(env.get("HTTP_AUTHORIZATION", "").encode(), self.auth):
            return error(401, "Check the access key")
        if env.get("CONTENT_TYPE", "").split(";")[0].lower().strip() != "application/json":
            return error(415, "Use application/json")
        size = int(env.get("CONTENT_LENGTH") or 0)
        if not 0 < size <= 16384:
            return error(413, "Expected 1 to 16384 bytes")
        try:
            data = json.loads(env["wsgi.input"].read(size).decode("utf8"))
            if not isinstance(data, dict):
                raise ValueError
            if path == "/voice":
                return self.change(data.get("voice"), reply, error)
            text = data.get("input")
            if not isinstance(text, str) or not text.strip() or len(text) > 1500:
                return error(400, "Expected 1 to 1500 characters of input")
            text.encode("utf8")
            speed = data.get("speed", 1.0)
            if type(speed) not in (float, int) or not 0.75 <= speed <= 1.5:
                return error(400, "Speed must be 0.75 to 1.50")
            if data.get("response_format", "wav") != "wav":
                return error(400, "Only WAV is available")
            if data.get("voice", "default") not in (self.voice, self.voice.split("-")[1], "default", "alloy"):
                return error(400, "That voice is not active. Select it first.")
        except (ValueError, RecursionError):
            return error(400, "Invalid JSON or Unicode")
        # Reading from another device proves it holds the device key, so setup is done.
        # Native clients never call /session. Local self-tests must not end pairing.
        if not ipaddress.ip_address(env["REMOTE_ADDR"]).is_loopback:
            self.confirm()
        if not self.slots.acquire(False):
            return error(429, "Reader busy. Try again shortly.")
        try:
            if not self.lock.acquire(timeout=60):
                return error(503, "Reader busy. Try again shortly.")
            try:
                audio = self.engine.render(text.strip(), speed)
                self.requests += 1
            except ValueError:
                return error(422, "Try a shorter passage with readable words")
            except Exception as exc:
                logging.error("Synthesis failed (%s)", type(exc).__name__)
                return error(500, "Synthesis failed")
            finally:
                self.lock.release()
            return reply(200, audio, "audio/wav")
        finally:
            self.slots.release()


if __name__ == "__main__":
    from waitress import serve
    keyfile = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "key"
    state = os.getenv("STATE_DIRECTORY")
    chosen = saved_voice(state)
    try:
        voice = load(chosen)
    except Exception:
        if chosen == DEFAULT:
            raise
        logging.error("Saved voice failed to load. Using the default.")
        voice = load(DEFAULT)
    setup = keyfile.with_name("setup")
    app = Application(voice, keyfile.read_text().strip(),
                      setup.read_text().strip() if setup.is_file() else "",
                      state)
    serve(app, host=os.getenv("BIND", "0.0.0.0"), port=8000,
          threads=6, connection_limit=32, channel_timeout=240,
          max_request_header_size=8192, max_request_body_size=16385,
          outbuf_overflow=10 * 1024 * 1024, expose_tracebacks=False)
