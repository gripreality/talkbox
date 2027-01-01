"""One resident CPU voice. The HTTP layer serializes calls to this class."""
import io
import json
import logging
import os
import re
import wave
from pathlib import Path

import numpy as np
import onnxruntime as ort
from piper_tts import PiperVoice, PiperConfig, SynthesisConfig

from voices import DEFAULT, FOLDER


def segments(phones, limit=120):
    # Cap the model's working set even for long unpunctuated text or numbers.
    while len(phones) > limit:
        n = next((i for i in range(limit, limit // 2, -1) if phones[i] == " "), limit)
        yield phones[:n]
        phones = phones[n + int(phones[n] == " "):]
    if phones:
        yield phones


class Engine:
    def __init__(self, name=DEFAULT):
        self.name = name
        model = FOLDER / (name + ".onnx")
        ort.disable_telemetry_events()
        logging.getLogger("piper_tts").setLevel(logging.ERROR)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = min(os.cpu_count() or 1, 4)
        opts.inter_op_num_threads = 1
        opts.enable_cpu_mem_arena = False
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        cfg = PiperConfig.from_dict(json.loads(Path(str(model) + ".json").read_text()))
        session = ort.InferenceSession(str(model), opts, providers=["CPUExecutionProvider"])
        self.voice = PiperVoice(session=session, config=cfg)
        self.rate = cfg.sample_rate

    def render(self, text, speed):
        # Treat input as prose, including literal brackets (no raw phoneme blocks).
        text = re.sub(r'[\[\]\x00-\x1f]+', ' ', text)
        sentences = self.voice.phonemize(text)
        if sum(map(len, sentences)) > 3500 or len(sentences) > 100:
            raise ValueError("Too much audio")
        config = SynthesisConfig(length_scale=1.0 / speed)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, self.rate, 0, "NONE", "NONE"))
            for sentence in sentences:
                for group in segments(sentence):
                    ids = self.voice.phonemes_to_ids(group)
                    signal = self.voice.phoneme_ids_to_audio(ids, config)
                    if not signal.size:
                        continue
                    if wav.getnframes():
                        wav.writeframesraw(bytes(2 * int(0.10 * self.rate)))
                    scale = 31000.0 / max(0.001, float(np.max(np.abs(signal))))
                    wav.writeframesraw((signal * scale).astype("<i2").tobytes())
                    if wav.getnframes() > 180 * self.rate:
                        raise ValueError("Too much audio")
            if not wav.getnframes():
                raise ValueError("Nothing to say")
        return buf.getvalue()
