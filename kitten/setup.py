#!/usr/bin/env python3
"""Install Kitten TTS voices next to Piper and time them on this machine. Run through update-kitten.sh."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import wave

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, os.getenv("TALKBOX_SERVER", "/opt/lanreader/server"))
import voices  # noqa: E402

API = "http://127.0.0.1:8000"
KEY = Path(os.getenv("TALKBOX_KEY", "/etc/lanreader/key"))
HF = os.getenv("HF_ENDPOINT", "https://huggingface.co")
SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))
# Speaker order in the converted 0.8 voices.bin.
NAMES = ("jasper", "bella", "bruno", "luna", "hugo", "rosie", "leo", "kiki")
NANO_SPEED = (.8, .8, .8, .8, .9, .8, .8, .8)
MODELS = {
    "kitten2pico": ("Kitten 2 Pico", "KittenML/kitten-tts-2-pico"),
}
# Below real time on a CM4. Useful on faster boards.
SLOW = {
    "kitten2nano": ("Kitten 2 Nano", "KittenML/kitten-tts-2-nano"),
    "kitten08nano": ("Kitten 0.8 Nano", "kitten-nano-en-v0_8-fp32",
                     "16092117bfe591ddcd58d078e1454603b8e1caea46f85653b2c2efae76bd883e"),
    "kitten08micro": ("Kitten 0.8 Micro", "kitten-micro-en-v0_8",
                      "85faaea7511ca9d1d2f251fed0a4553bdf0d1ee046102fa60ddd8046c751f76f"),
    "kitten08mini": ("Kitten 0.8 Mini", "kitten-mini-en-v0_8",
                     "518f9b130320f690d5b5476df77bde4215fca67773cda16710318e5081234b9d"),
}
SAMPLE = ("The quick update finished at 6:45 PM on December 31st, and everything worked. "
          "Would you like me to read the next chapter, or should we stop here for tonight?")


def fetch(url, check, expected):
    data = bytearray()
    with urllib.request.urlopen(url, timeout=60) as response:
        while block := response.read(1 << 20):
            check.update(block)
            data += block
    if check.hexdigest() != expected:
        raise ValueError("Checksum mismatch for " + url.rsplit("/", 1)[1])
    return bytes(data)


def version_08(source, digest, folder, title, nano):
    raw = fetch(f"{SHERPA}{source}.tar.bz2", hashlib.sha256(), digest)
    found = {}
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for item in archive:
            base = item.name.rsplit("/", 1)[-1]
            if item.isfile() and (base.endswith(".onnx") or base == "voices.bin"):
                found["model" if base.endswith(".onnx") else "voices"] = archive.extractfile(item).read()
    (folder / "model.onnx").write_bytes(found["model"])
    packs = np.frombuffer(found["voices"], "<f4").reshape(len(NAMES), 400, 256)
    np.savez(folder / "voices.npz", **dict(zip(NAMES, packs)))
    speeds = NANO_SPEED if nano else (1.0,) * len(NAMES)
    return {"family": 1, "title": title, "voices": {n: {"speed": s} for n, s in zip(NAMES, speeds)}}


def version_2(repo, folder, title):
    with urllib.request.urlopen(f"{HF}/api/models/{repo}", timeout=30) as response:
        revision = json.load(response)["sha"]  # Use one revision for every file.
    with urllib.request.urlopen(f"{HF}/api/models/{repo}/tree/{revision}", timeout=30) as response:
        listing = {row["path"]: row for row in json.load(response)}

    def get(name):
        row = listing[name]
        check = hashlib.sha256() if row.get("lfs") else hashlib.sha1(b"blob %d\0" % row["size"])
        return fetch(f"{HF}/{repo}/resolve/{revision}/{name}", check, (row.get("lfs") or row)["oid"])

    config = json.loads(get("config.json"))
    if config.get("type") != "KITTEN2_TINY" or config.get("phonemizer", "v1") != "v1":
        raise ValueError("This version of the model is not supported")
    english = config["languages"]["en"]
    vocab = json.loads(get(config.get("vocab", "vocab.json")))
    (folder / "model.onnx").write_bytes(get(english.get("model_files", {}).get("int8") or english["model_file"]))
    (folder / "voices.npz").write_bytes(get(english["voices"]))
    with np.load(folder / "voices.npz") as packs:
        keys = [v["key"] for v in config["voices"]["en"] if v["key"] in packs.files]
    return {"family": 2, "title": title, "revision": revision, "vocab": vocab, "voices": {k: {} for k in keys}}


def install(model, spec):
    base = voices.FOLDER / "kitten"
    if model in voices.kitten_meta():
        print(f"{spec[0]} is already installed")
        return
    print(f"Downloading {spec[0]} ...", flush=True)
    base.mkdir(mode=0o755, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as work:
        folder = Path(work) / model
        folder.mkdir()
        meta = (version_2(spec[1], folder, spec[0]) if len(spec) == 2
                else version_08(spec[1], spec[2], folder, spec[0], model == "kitten08nano"))
        (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        for file in folder.iterdir():
            file.chmod(0o644)
        folder.chmod(0o755)
        shutil.rmtree(base / model, ignore_errors=True)
        folder.replace(base / model)


def call(path, body=None):
    request = urllib.request.Request(API + path, data=json.dumps(body).encode() if body else None, headers={
        "Authorization": "Bearer " + KEY.read_text().strip(), "Content-Type": "application/json"})
    with LOCAL.open(request, timeout=600) as response:
        return response.read()


def measure(name):
    """Time speech through the live service. A warm-up request is not counted."""
    call("/voice", {"voice": name})
    call("/v1/audio/speech", {"input": "Warming up."})
    start = time.monotonic()
    audio = call("/v1/audio/speech", {"input": SAMPLE})
    took = time.monotonic() - start
    with wave.open(io.BytesIO(audio)) as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), "<i2")
        length = wav.getnframes() / wav.getframerate()
    if length < 3 or np.abs(samples).max() < 1000:
        raise ValueError("The model produced no usable speech")
    return length, took


def compare(names):
    original = json.loads(call("/health"))["voice"]
    rows = []
    try:
        for name in dict.fromkeys([original, *names]):
            print(f"Timing {voices.label(name)} ...", flush=True)
            try:
                rows.append((name, *measure(name)))
            except (OSError, ValueError, KeyError) as error:
                print(f"  failed ({error})")
                rows.append((name, 0, 0))
    finally:
        call("/voice", {"voice": original})
    print(f"\n{'Voice':34}{'Speed':>8}{'Wait':>8}  Result")
    for name, length, took in rows:
        rate = length / took if took else 0
        verdict = ("failed" if not took else "smooth" if rate >= 1.2
                   else "borderline" if rate >= 1 else "pauses between parts")
        print(f"{voices.label(name):34}{rate:7.2f}x{took:7.1f}s  {verdict}")
    print("\nSpeed is seconds of speech made per second of work. Below 1x, playback has to wait.")
    print(f"Still using {voices.label(original)}. Pick any voice in the menu on the web page.")
    return rows


def remove():
    current = json.loads(call("/health"))["voice"]
    if voices.kitten_parts(current):
        call("/voice", {"voice": voices.DEFAULT})
        print("Switched back to", voices.label(voices.DEFAULT))
    shutil.rmtree(voices.FOLDER / "kitten", ignore_errors=True)
    print("Removed the Kitten voices. Piper voices are unchanged.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="also try the larger models, which pause on a CM4")
    parser.add_argument("--remove", action="store_true")
    args = parser.parse_args()
    if args.remove:
        remove()
        return
    if shutil.disk_usage(voices.FOLDER).free < 500 * 1024 ** 2:
        sys.exit("Free at least 500 MB first.")
    for model, spec in (MODELS | (SLOW if args.all else {})).items():
        try:
            install(model, spec)
        except (OSError, ValueError, KeyError, TypeError, tarfile.TarError) as error:
            print(f"  Skipped {spec[0]}: {error}")
    ready = voices.kitten_meta()
    if not ready:
        sys.exit("No Kitten model could be installed. Nothing else changed.")
    rows = compare([f"{model}-{next(iter(data['voices']))}" for model, data in ready.items()])
    for name, _, took in rows:
        parts = voices.kitten_parts(name)
        if parts and not took:
            shutil.rmtree(voices.FOLDER / "kitten" / parts[0], ignore_errors=True)
            print(f"Removed {ready[parts[0]]['title']} because it did not work here.")
    try:
        peak = subprocess.run(["systemctl", "show", "-P", "MemoryPeak", "lanreader"],
                              capture_output=True, text=True).stdout.strip()
        if peak.isdigit():
            print(f"Peak memory of the speech service: {int(peak) >> 20} MB of 700 MB allowed")
    except OSError:
        pass


if __name__ == "__main__":
    main()
