# Software and voice credits

LanReader source code is provided under GPL-3.0-or-later. See [LICENSE](LICENSE). The Windows rebuild instructions and complete C# source are in [clients/windows](clients/windows/README.md).

The installer obtains the following separately. Their authors retain their respective rights.

- [Piper](https://github.com/OHF-Voice/piper1-gpl) and its eSpeak NG phonemizer, ONNX Runtime, NumPy, Waitress and other packages from PyPI, pinned in [the ARM64 requirements](server/requirements-arm64.txt).
- The unmodified [Cori medium model and model card](https://huggingface.co/rhasspy/piper-voices/tree/8d2c956a41f53fda9e69322732b123196795ab29/en/en_GB/cori/medium), from rhasspy/piper-voices. The model card credits the recordings of LibriVox reader Cori Samuel, reader 92 of the [Hi-Fi Multi-Speaker English TTS Dataset](https://www.openslr.org/109/), NVIDIA Corporation, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See Bakhturina, Lavrukhin, Ginsburg and Zhang, [Hi-Fi Multi-Speaker English TTS Dataset](https://arxiv.org/abs/2104.01497), Interspeech 2021. Review the original card and applicable terms for your use.
- Raspberry Pi OS and Linux distribution packages through their respective repositories.

The archive includes no third-party voice weights or operating system image.

## Optional downloads and the 3.5-inch panel

These voices are not part of this repository or its images. `lanreaderctl voice` and `update-kitten.sh` download them from their publishers when asked.

- **Kitten TTS** models and voices by [KittenML](https://github.com/KittenML/KittenTTS), Apache-2.0. The 0.8 files come from the [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) conversions. `server/kitten.py` follows KittenML's published inference steps.
- The eSpeak to Kitten 2 phoneme table in `server/kitten.py` follows [misaki](https://github.com/hexgrad/misaki), Apache-2.0.
- **Piper voices** from [piper-voices](https://huggingface.co/rhasspy/piper-voices). Each has its own dataset licence in its `MODEL_CARD`. HFC Female is CC BY-NC-SA 4.0, so it is not for commercial use.
- The MPI3501 panel wiring and controller start-up values match the `tft35a` overlay in [LCD-show](https://github.com/goodtft/LCD-show).
