"""Voice names, labels and the download catalogue. Standard library only."""
import os
from pathlib import Path
import re

DEFAULT = "en_GB-cori-medium"
FOLDER = Path(os.getenv("VOICE_DIR", "/opt/lanreader/voice"))
NAME = re.compile(r"([a-z]{2})_([A-Z]{2})-([a-z0-9_]+)-(x_low|low|medium|high)")
REGIONS = {"GB": "UK"}
# Medium Piper voices. Larger models risk falling behind playback on a CM4.
CATALOG = {
    "cori": (DEFAULT, "Cori", "UK female"),
    "alan": ("en_GB-alan-medium", "Alan", "UK male"),
    "amy": ("en_US-amy-medium", "Amy", "US female"),
    "kristin": ("en_US-kristin-medium", "Kristin", "US female"),
    "lessac": ("en_US-lessac-medium", "Lessac", "US female"),
    "hfc_female": ("en_US-hfc_female-medium", "HFC Female", "US female"),
    "hfc_male": ("en_US-hfc_male-medium", "HFC Male", "US male"),
    "ryan": ("en_US-ryan-medium", "Ryan", "US male"),
}


def installed(folder=None):
    folder = folder or FOLDER
    return sorted(f.stem for f in folder.glob("*.onnx")
                  if NAME.fullmatch(f.stem) and f.with_name(f.name + ".json").is_file())


def label(name):
    match = NAME.fullmatch(name)
    if not match:
        return name
    language, region, person, _ = match.groups()
    title = next((t for full, t, _ in CATALOG.values() if full == name),
                 person.replace("_", " ").title())
    language = "English" if language == "en" else language
    return f"{title} / {language} ({REGIONS.get(region, region)})"
