# Software and voice credits

LanReader source code is provided under GPL-3.0-or-later. See [LICENSE](LICENSE). The Windows rebuild instructions and complete C# source are in [clients/windows](clients/windows/README.md).

The installer obtains the following separately. Their authors retain their respective rights.

- [Piper](https://github.com/OHF-Voice/piper1-gpl) and its eSpeak NG phonemizer, ONNX Runtime, NumPy, Waitress and other packages from PyPI, pinned in [the ARM64 requirements](server/requirements-arm64.txt).
- The unmodified [Cori medium model and model card](https://huggingface.co/rhasspy/piper-voices/tree/8d2c956a41f53fda9e69322732b123196795ab29/en/en_GB/cori/medium), from rhasspy/piper-voices. The model card credits the recordings of LibriVox reader Cori Samuel, reader 92 of the [Hi-Fi Multi-Speaker English TTS Dataset](https://www.openslr.org/109/), NVIDIA Corporation, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See Bakhturina, Lavrukhin, Ginsburg and Zhang, [Hi-Fi Multi-Speaker English TTS Dataset](https://arxiv.org/abs/2104.01497), Interspeech 2021. Review the original card and applicable terms for your use.
- Raspberry Pi OS and Linux distribution packages through their respective repositories.

The archive includes no third-party voice weights or operating system image.
