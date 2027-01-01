# LanReader HTTP API

Default base URL `http://tts.local:8000`. The service accepts loopback, private and link-local IPv4 sources. Use a trusted LAN. Access keys belong in the Authorization request header, never in a URL.

| Method and path | Authentication | Response |
| --- | --- | --- |
| GET / | None | Browser player |
| GET /health | None | JSON with status, voice, busy flag and successful speech request count since startup, plus `pairing` and `clients` availability flags |
| GET /voices | None | JSON with installed `voices`, display `labels` and the `current` voice |
| POST /voice | Bearer device key | Switch everyone to an installed voice, e.g. `{"voice":"en_US-ryan-medium"}`. Kept across restarts |
| GET /Clients.zip | None | Companion apps on the ready-to-flash image |
| POST /pair | Bearer setup code | JSON with the permanent device key in `setup_key` while pairing is open |
| GET /session | Bearer device key | JSON with the current voice. Also finishes any pending pairing |
| POST /v1/audio/speech | Bearer | PCM WAV, 16-bit mono, 22,050 Hz for the catalogue voices. From another device, this also finishes any pending pairing |

## First connection on the public image

Use the [browser instructions](image/README.md) for normal setup. For an API client, send an empty POST to `/pair` with the entire code including `pair-` as the bearer token. Save the returned device key privately, then send GET `/session` with that key. Until this confirmation you can retry the exchange, including after a reboot. Confirmation permanently disables the code and triggers cleanup. A setup code never authorises speech. Source installations have no setup code.

## Example from Bash

Run on a client in a directory where you can write a new file called `sample.wav`. Use your saved device key, the key from the source installer or `sudo lanreaderctl key` on the Pi.

```bash
read -rsp "LanReader key: " LANREADER_KEY
echo
printf 'Authorization: Bearer %s\n' "$LANREADER_KEY" | curl --noproxy '*' --fail --show-error --silent \
  -H @- -H 'Content-Type: application/json' \
  -d '{"model":"tts-1","input":"Your local reader is ready.","voice":"default","speed":1.0,"response_format":"wav"}' \
  http://tts.local:8000/v1/audio/speech -o sample.wav
unset LANREADER_KEY
```

Open the file in your audio player. The endpoint implements a subset of the OpenAI speech request shape. One voice is active at a time. No OpenAI account or internet call is involved.

- **input** is required. Supply 1–1,500 characters of plain text. Aim for about 100 characters first, then 250–320 per request for interactive use. JSON request bodies are limited to 16 KiB.
- **speed** defaults to 1.0 and supports 0.75–1.5.
- **response_format** defaults to `wav`. No other format is supported. The response is a complete file per request.
- **voice** is optional. Use `default`, `alloy` or the active voice. Anything else returns 400. Switch with POST `/voice`. **model** is ignored.
- Do not send SSML or expect word timestamps. This is an English voice. Non-prose data, punctuation, URLs, long IDs and numbers may need cleanup for natural pronunciation.
- No cross-origin web page access is enabled. Use the same-origin web player, the extension with the user’s server permission, or a native client.

The engine is single-user at a time, with at most two additional requests waiting for the inference lock. A waiting request can time out after 60 seconds. The engine caps phoneme count, sentence count and generated audio length to reduce memory pressure.

| HTTP result | Meaning |
| --- | --- |
| 400, 413, 415 | Check the JSON, body size and content type |
| 401, 403 | Check the access key and network |
| 422 | Try a shorter passage containing readable words |
| 429, 503 | Busy. Back off and retry |
| 500 | Inspect service logs |

## Verification

On the installed Pi run `sudo lanreaderctl test` to check the **running** service. Inspect `systemctl status lanreader` after a reboot to confirm startup. Open the player on another device, submit two sentences and verify playback and stop on that device.

For local code tests, run these from the extracted package directory on the Pi. Stop the production service first on low-memory systems to avoid loading a second model. The panel test uses Pillow and DejaVu fonts. These commands use the source installer’s virtual environment. On the image use `PYTHONPATH=/opt/lanreader/lib python3 -B tests/test_api.py` for API tests.

```bash
/opt/lanreader/venv/bin/python -B tests/test_api.py
python3 -B image/test_provision.py
python3 -B panel/test_panel.py
```

Before packaging, the ARM64 wheel set, Python 3.13, the Cori model and authenticated WAV generation were exercised under Cortex-A72 user-mode emulation. Tests also covered HTTP validation, browser playback in Chromium, selection flow with simulated extension APIs, simulated panel events and rendering, Linux CLI and C# client requests to the real engine. The test environment did not boot Raspberry Pi OS on the target board, run Windows, load the unpacked extension under real browser permissions, or exercise physical audio or display devices. The installer tests synthesis again on the actual hardware.
