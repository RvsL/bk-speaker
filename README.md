# Smart Speaker (`v0.2-mpy-boris-streaming`)

Working checkpoint of the ESP32-S3 smart voice speaker prototype running MicroPython, connected to **Open WebUI (`boris-v20`)** with server-side wake-word detection, sentence-level streaming TTS, multi-turn conversation window, and stop-phrase support.

## Enclosure Render

| Assembled | Exploded |
|---|---|
| ![Burger Speaker Assembled](docs/burger_speaker_assembly.png) | ![Burger Speaker Exploded](docs/burger_speaker_exploded.png) |

## Architecture

```
Home bench:  ESP32-S3 --(Wi-Fi)--> tcp_proxy.py (MacBook over VPN) --> agnt-p-app03:8765
Office:      ESP32-S3 --(Wi-Fi)--------------------------------------> agnt-p-app03:8765

agnt-p-app03:8765 (bk-speaker-gateway.service)
  ├─ Local wake word: faster-whisper tiny (int8, CPU) -> "Окей Борис" / "OK Boris"
  ├─ STT:             LiteLLM gateway -> routerai/whisper-large-v3-turbo
  ├─ LLM + MCP:       local Open WebUI (127.0.0.1:8080) -> boris-v20 (configured MCP tools via OI_TOOL_IDS)
  ├─ Chat history:    saved in Open WebUI under per-device user (e.g. "Колонка 1"), 60s inactivity TTL
  └─ Streaming TTS:   LiteLLM gateway -> routerai/gemini-3.8-flash-lite-tts (voice: Puck, 24 kHz 16-bit PCM)
```

## Hardware & Pinout (`xiaozhi-esp32` / `bread-compact-wifi` compatible)

- **MCU:** `ESP32-S3-DevKitC-1 N16R8` (16 MB Flash, 8 MB Octal PSRAM, RGB LED on `GPIO 48`, `BOOT` button on `GPIO 0`)
- **MicroPython Firmware:** `ESP32_GENERIC_S3-SPIRAM_OCT-20260824-v1.29.0.bin` (`MicroPython v1.29.0`)
- **Mic (`INMP441`, I2S0 RX, 16 kHz 32-bit mono):**
  - `VDD` → `3V3`, `GND` → `GND`, `L/R` → `GND`
  - `WS` → `GPIO 4`, `SCK` → `GPIO 5`, `SD` → `GPIO 6`
- **Amp (`MAX98357A`, I2S1 TX, 24 kHz 16-bit mono) + 45–50 mm speaker:**
  - `Vin` → `3V3` *(note: clone board `5V` pin was unpowered over USB; `MAX98357A` runs cleanly on `3.3V`)*
  - `GND` → `GND`, `DIN` → `GPIO 7`, `BCLK` → `GPIO 15`, `LRC` → `GPIO 16`
  - `GAIN` and `SD` left unconnected

## Repository Layout

- `esp32/main.py` — MicroPython firmware: continuous VAD listening (`I2S(0)` kept open to avoid DC settling ramp), `X-Device-Id`, 9s post-reply conversation window, `BOOT` button push-to-talk and instant playback abort.
- `esp32/config.example.py` — template for `esp32/config.py` (Wi-Fi creds, gateway URL, `DEVICE_ID`).
- `server/gateway.py` — server-side voice gateway (runs on `agnt-p-app03`).
- `server/requirements.txt` — pinned Python 3.12.3 dependencies (`faster-whisper==1.2.1`, `ctranslate2==4.9.5`, `numpy==2.5.5`, `onnxruntime==1.32.0`).
- `server/bk-speaker-gateway.service` — `systemd` unit template.
- `server/.env.example`, `server/devices.example.json` — server config templates.
- `tcp_proxy.py` — dumb TCP forwarder (`0.0.0.0:8765 -> agnt-p-app03:8765`) for home testing over VPN.
- `cad/burger_speaker.py` — build123d CAD source for the speaker enclosure.

## Open WebUI Setup

- Create a group (e.g. `speakers`) with `features.api_keys=true` and `read` grant on the target model (`boris-v20`).
- Create a service user per speaker (e.g. `Колонка 1`), add to the group, issue an API key, and put it in `devices.json`.
- To add another speaker (`kolonka-2`): create user, add to group, issue API key, add entry to `devices.json`, set `DEVICE_ID = "kolonka-2"` in `esp32/config.py`.

## Recovery / Rollback

1. **Flash MicroPython** (if wiped):
   ```bash
   esptool.py --chip esp32s3 --port /dev/cu.usbmodem* erase_flash
   esptool.py --chip esp32s3 --port /dev/cu.usbmodem* write_flash -z 0x0 firmware/ESP32_GENERIC_S3-SPIRAM_OCT-20260824-v1.29.0.bin
   ```
2. **Upload ESP32 files:** copy `esp32/config.py` (from `config.example.py`) and `esp32/main.py` to board root and soft-reboot.
3. **Server deploy (`agnt-p-app03`):**
   ```bash
   python3 -m venv /opt/bk-speaker-gateway/.venv
   /opt/bk-speaker-gateway/.venv/bin/pip install -r server/requirements.txt
   cp server/gateway.py /opt/bk-speaker-gateway/
   # Create .env and devices.json from *.example* templates (chmod 600)
   sudo cp server/bk-speaker-gateway.service /etc/systemd/system/
   sudo systemctl daemon-reload && sudo systemctl enable --now bk-speaker-gateway.service
   ```
4. **Home bench proxy (MacBook):** `python3 -u tcp_proxy.py` (requires VPN connected).
