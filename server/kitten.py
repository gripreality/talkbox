"""Experimental Kitten TTS voices. Uses the ONNX Runtime, NumPy and eSpeak NG that Piper already needs.

Models by KittenML, Apache-2.0. Installed by kitten/setup.py into <voices>/kitten/<model>/.
"""
import io
import json
import re
import unicodedata
import wave

import numpy as np
import onnxruntime as ort
from piper_tts.phonemize_espeak import ESPEAK_LOCK, EspeakPhonemizer

from voices import FOLDER, kitten_parts

RATE = 24000
# Symbol table of the 0.8 models. The index is the token id.
SYMBOLS = ('$;:,.!?\u00a1\u00bf\u2014\u2026"\u00ab\u00bb"" ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
           "ɑɐɒæɓʙβɔɕçɗɖðʤəɘɚɛɜɝɞɟʄɡɠɢʛɦɧħɥʜɨɪʝɭɬɫɮʟɱɯɰŋɳɲɴøɵɸθœɶʘɹɺɾɻʀʁɽʂʃʈʧʉʊʋⱱʌɣɤʍχʎʏʑʐʒʔʡʕʢǀǁǂǃ"
           "ˈˌːˑʼʴʰʱʲʷˠˤ˞↓↑→↗↘'\u0329'ᵻ")
# eSpeak IPA to the alphabet of the Kitten 2 models, longest first.
# Follows the US English rules in misaki's EspeakFallback (Apache-2.0).
MISAKI = (("aɪ", "I"), ("aʊ", "W"), ("dʒ", "ʤ"), ("eɪ", "A"), ("tʃ", "ʧ"), ("ɔɪ", "Y"),
          ("oʊ", "O"), ("əl", "ᵊl"), ("n\u0329", "ᵊn"), ("l\u0329", "ᵊl"), ("ɜːɹ", "ɜɹ"),
          ("ɜː", "ɜɹ"), ("ɪə", "iə"), ("ɚ", "əɹ"), ("ɐ", "ə"), ("ɾ", "T"), ("ʔ", "t"),
          ("r", "ɹ"), ("ɹɹ", "ɹ"), ("ʲo", "jo"), ("ʲə", "jə"), ("ʲ", ""), ("x", "k"), ("ç", "k"), ("ɬ", "l"), ("ː", ""), ("\u0329", ""),
          ("e", "A"), ("o", "ɔ"))


ENDS = re.compile(r"(?<=[.!?;:])(?<!\b[A-Z]\.)(?<!\b(?:Dr|Mr|Ms|St|Jr|Sr|vs)\.)(?<!\b(?:Mrs|etc)\.)(?<!\bProf\.)\s+")


def trim(wav):
    """Cut long silences at both ends. Keep 60 ms."""
    loud = np.flatnonzero(np.abs(wav) > 0.01)
    if not loud.size:
        return wav[:0]
    return wav[max(0, loud[0] - 1440):loud[-1] + 1440]


def sentences(text, limit):
    """Split at sentence ends, then at spaces. Every piece ends with punctuation."""
    for part in ENDS.split(text.strip()):
        while part:
            cut = len(part) if len(part) <= limit else part.rfind(" ", 1, limit)
            cut = cut if cut > 0 else limit
            piece, part = part[:cut].strip(), part[cut:].strip()
            if re.search(r"\w", piece):
                yield piece if piece[-1] in ".!?,;:" else piece + ("," if part else ".")


class KittenEngine:
    def __init__(self, name):
        self.name = name
        model, voice = kitten_parts(name)
        folder = FOLDER / "kitten" / model
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        with np.load(folder / "voices.npz") as packs:
            self.pack = packs[voice].astype(np.float32)
        self.second = meta["family"] == 2
        self.prior = meta["voices"][voice].get("speed", 1.0)
        self.vocab = meta.get("vocab") or {s: i for i, s in enumerate(SYMBOLS)}
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        opts.inter_op_num_threads = 1
        opts.enable_cpu_mem_arena = False
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = ort.InferenceSession(str(folder / "model.onnx"), opts,
                                            providers=["CPUExecutionProvider"])
        self.espeak = EspeakPhonemizer()
        self.rate = RATE

    def phonemes(self, text):
        with ESPEAK_LOCK:
            groups = self.espeak.phonemize("en-us", text)
        phones = unicodedata.normalize("NFC", " ".join("".join(g).strip() for g in groups)).strip()
        if self.second:
            for old, new in MISAKI:
                phones = phones.replace(old, new)
            return phones
        # Upstream 0.8 separates words and punctuation with single spaces.
        return " ".join(re.findall(r"\w+|[^\w\s]", phones))

    def speak(self, text, speed, first):
        ids = [0] + [self.vocab[c] for c in self.phonemes(text) if c in self.vocab] + [10, 0]
        row = len(ids) - 1 if self.second else len(text)
        style = self.pack[min(row, len(self.pack) - 1)][None]
        wav, durations = self.session.run(None, {
            "input_ids": np.array([ids], np.int64), "style": style,
            "speed": np.array([speed * self.prior], np.float32)})
        wav = np.nan_to_num(np.asarray(wav, np.float32).reshape(-1)).clip(-1, 1)
        if self.second:
            # 600 samples per frame. Drop the padding around joins and the end token.
            start = 0 if first else max(0, int(durations[0]) - 1) * 600
            stop = len(wav) - max(0, int(durations[-1]) - 1) * 600
        else:
            start, stop = 0, len(wav) - 5000
        wav = wav[start:stop].copy() if stop > start else wav.copy()
        wav = trim(wav)
        fade = min(120, len(wav) // 8)
        if fade:
            wav[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)
            wav[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
        return wav

    def render(self, text, speed):
        text = re.sub(r"[\[\]\x00-\x1f]+", " ", text)
        buf, total = io.BytesIO(), 0
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", "NONE"))
            for index, piece in enumerate(sentences(text, 220)):
                signal = self.speak(piece, speed, index == 0)
                if not signal.size:
                    continue
                if total:
                    wav.writeframesraw(bytes(2 * int(0.15 * RATE)))
                scale = 31000.0 / max(0.001, float(np.max(np.abs(signal))))
                wav.writeframesraw((signal * scale).astype("<i2").tobytes())
                total += signal.size
                if total > 180 * RATE:
                    raise ValueError("Too much audio")
            if not total:
                raise ValueError("Nothing to say")
        return buf.getvalue()
