import gc
import json
import math
import network
import socket
import struct
import time
import urequests
from machine import I2S, Pin
import neopixel
import config

# Built-in RGB LED on ESP32-S3-DevKitC-1 (GPIO 48)
np = neopixel.NeoPixel(Pin(config.LED_PIN, Pin.OUT), 1)

# I2S pinout (xiaozhi-esp32 bread-compact-wifi compatible)
MIC_SCK = 5
MIC_WS = 4
MIC_SD = 6
SPK_BCLK = 15
SPK_LRC = 16
SPK_DIN = 7

# TTP223 capacitive touch button (VCC=GPIO9, I/O=GPIO10, GND=GPIO11)
TOUCH_VCC_PIN = 9
TOUCH_IO_PIN = 10
TOUCH_GND_PIN = 11

MIC_RATE = 16000
CHUNK_BYTES = 4096          # 1024 samples of 32-bit mono = 64 ms
PREROLL_CHUNKS = 8          # ~512 ms pre-roll so start of "OK Boris" is never clipped
MAX_REC_S = 10
MAX_REC_BYTES = MIC_RATE * 4 * MAX_REC_S  # 640 KB in PSRAM

# VAD parameters (calibrated for INMP441 >> 14; rejects keyboard typing)
VAD_MIN_THRESH = 900        # absolute floor above quiet room / keyboard clicks
VAD_MULT_NUM = 32           # threshold = max(VAD_MIN_THRESH, noise_floor * 3.2)
VAD_MULT_DEN = 10
SILENCE_CHUNKS_WAKE = 9     # ~575 ms silence ends wake phrase (fast chime response)
SILENCE_CHUNKS_FOLLOWUP = 12  # ~770 ms silence ends followup question
WAKE_MAX_CHUNKS = 110       # ~7.0 s max utterance in wake mode
FOLLOWUP_MAX_CHUNKS = 150   # ~9.6 s max utterance in followup mode
FOLLOWUP_WAIT_MS = 9000     # 9 s window to start speaking after wake chime

def set_led(r, g, b):
    np[0] = (r, g, b)
    np.write()

def is_pressed(btn, touch=None):
    if btn is not None and btn.value() == 0:
        return True
    if touch is not None and touch.value() == 1:
        return True
    return False

def parse_bridge_host_port():
    url = config.BRIDGE_URL
    if "://" in url:
        url = url.split("://", 1)[1]
    hostport = url.split("/", 1)[0]
    if ":" in hostport:
        h, p = hostport.split(":", 1)
        return h, int(p)
    return hostport, 80

BRIDGE_HOST, BRIDGE_PORT = parse_bridge_host_port()
DEVICE_ID = getattr(config, "DEVICE_ID", "kolonka-1")

def play_chime_local(freqs=(523, 784), dur_ms=110, amp=8000, rate=16000):
    spk = None
    try:
        spk = I2S(
            1,
            sck=Pin(SPK_BCLK),
            ws=Pin(SPK_LRC),
            sd=Pin(SPK_DIN),
            mode=I2S.TX,
            bits=16,
            format=I2S.MONO,
            rate=rate,
            ibuf=8192,
        )
        n = int(rate * dur_ms / 1000)
        buf = bytearray(n * 2)
        for f in freqs:
            for i in range(n):
                env = 1.0 - (i / n) * 0.6
                v = int(amp * env * math.sin(2 * math.pi * f * i / rate))
                struct.pack_into("<h", buf, i * 2, v)
            spk.write(buf)
        spk.write(bytearray(3200))
    except Exception as e:
        print("[BEEP ERR]", repr(e))
    finally:
        if spk is not None:
            spk.deinit()

def open_mic():
    mic = I2S(
        0,
        sck=Pin(MIC_SCK),
        ws=Pin(MIC_WS),
        sd=Pin(MIC_SD),
        mode=I2S.RX,
        bits=32,
        format=I2S.MONO,
        rate=MIC_RATE,
        ibuf=16384,
    )
    # Discard initial ~830ms DC settling ramp of INMP441 (happens once at boot)
    tmp = bytearray(CHUNK_BYTES)
    for _ in range(13):
        mic.readinto(tmp)
    return mic

def drain_mic(mic, chunk, count=4):
    """Flush stale DMA buffer chunks without re-init ramp."""
    for _ in range(count):
        mic.readinto(chunk)

def chunk_energy(buf, n):
    """Fast DC-free mean absolute deviation on every 4th 32-bit sample (~256 samples/chunk)."""
    cnt = 0
    acc = 0
    for i in range(0, n, 16):
        acc += struct.unpack_from("<i", buf, i)[0] >> 14
        cnt += 1
    if cnt == 0:
        return 0
    mean = acc // cnt
    mad = 0
    for i in range(0, n, 16):
        d = (struct.unpack_from("<i", buf, i)[0] >> 14) - mean
        mad += -d if d < 0 else d
    return mad // cnt

def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        set_led(0, 0, 25)
        print("[WIFI] Connecting to", config.WIFI_SSID)
        wlan.connect(config.WIFI_SSID, config.WIFI_PASS)
        for _ in range(40):
            if wlan.isconnected():
                break
            time.sleep_ms(500)
    if wlan.isconnected():
        ip = wlan.ifconfig()[0]
        print("[WIFI] Connected! ESP32 IP:", ip)
        set_led(0, 18, 0)
        play_chime_local((523, 784), dur_ms=110, amp=8000)
        return ip
    else:
        print("[WIFI] Failed to connect")
        set_led(30, 0, 0)
        return None

def send_voice(audio_mv, nbytes, mode, btn=None, touch=None):
    """Send 32-bit 16kHz PCM to bridge /voice and stream 24kHz PCM reply into MAX98357A.
    Returns X-Action ('listen' | 'speak' | 'none' | 'error').
    """
    sock = None
    spk = None
    action = "none"
    try:
        addr = socket.getaddrinfo(BRIDGE_HOST, BRIDGE_PORT)[0][-1]
        sock = socket.socket()
        sock.settimeout(90)
        sock.connect(addr)

        hdr = (
            "POST /voice HTTP/1.1\r\n"
            "Host: {}:{}\r\n"
            "Content-Type: application/octet-stream\r\n"
            "Content-Length: {}\r\n"
            "X-Sample-Rate: {}\r\n"
            "X-Bits: 32\r\n"
            "X-Mode: {}\r\n"
            "X-Device-Id: {}\r\n"
            "Connection: close\r\n\r\n"
        ).format(BRIDGE_HOST, BRIDGE_PORT, nbytes, MIC_RATE, mode, DEVICE_ID).encode("utf-8")
        sock.sendall(hdr)

        sent = 0
        while sent < nbytes:
            end = min(sent + 4096, nbytes)
            sock.sendall(audio_mv[sent:end])
            sent = end

        sock.settimeout(0.15)
        deadline = time.ticks_add(time.ticks_ms(), 90000)
        resp_buf = b""
        while b"\r\n\r\n" not in resp_buf:
            if is_pressed(btn, touch):
                print("[VOICE] Cancelled while waiting")
                return "stop"
            if time.ticks_diff(deadline, time.ticks_ms()) <= 0:
                raise OSError("timeout")
            try:
                part = sock.recv(512)
            except OSError:
                continue
            if not part:
                break
            resp_buf += part
            if len(resp_buf) > 4096:
                break

        head, _, leftover = resp_buf.partition(b"\r\n\r\n")
        status_line = head.split(b"\r\n")[0].decode("utf-8", "ignore")
        if "204" in status_line:
            return "none"
        if "200" not in status_line:
            print("[VOICE HTTP ERR]", status_line, leftover[:160])
            set_led(40, 0, 0)
            play_chime_local((260, 200), dur_ms=130, amp=8000)
            return "error"

        out_rate = 24000
        action = "speak"
        for line in head.split(b"\r\n")[1:]:
            low = line.lower()
            if low.startswith(b"x-sample-rate:"):
                out_rate = int(line.split(b":", 1)[1].strip())
            elif low.startswith(b"x-action:"):
                action = line.split(b":", 1)[1].strip().decode("utf-8", "ignore").lower()

        if action == "listen":
            set_led(0, 30, 45)  # cyan: awake!
        elif action == "stop":
            set_led(20, 0, 25)  # purple: stopping
        else:
            set_led(0, 40, 10)  # bright green: speaking

        spk = I2S(
            1,
            sck=Pin(SPK_BCLK),
            ws=Pin(SPK_LRC),
            sd=Pin(SPK_DIN),
            mode=I2S.TX,
            bits=16,
            format=I2S.MONO,
            rate=out_rate,
            ibuf=16384,
        )

        rem = b""
        total_played = 0
        if leftover:
            data = leftover
            if len(data) % 2:
                rem = data[-1:]
                data = data[:-1]
            if data:
                spk.write(data)
                total_played += len(data)

        aborted = False
        deadline = time.ticks_add(time.ticks_ms(), 90000)
        while True:
            if action == "speak" and is_pressed(btn, touch):
                print("[VOICE] Stopped by button/touch")
                aborted = True
                action = "stop"
                break
            if time.ticks_diff(deadline, time.ticks_ms()) <= 0:
                break
            try:
                chunk = sock.recv(4096)
            except OSError:
                continue
            if not chunk:
                break
            if rem:
                chunk = rem + chunk
                rem = b""
            if len(chunk) % 2:
                rem = chunk[-1:]
                chunk = chunk[:-1]
            if chunk:
                spk.write(chunk)
                total_played += len(chunk)

        if not aborted and action != "listen":
            spk.write(bytearray(3200))
        print("[VOICE] mode={} action={} played={}B @{}Hz".format(mode, action, total_played, out_rate))
        return action
    except Exception as e:
        print("[VOICE EXC]", repr(e))
        set_led(40, 0, 0)
        play_chime_local((260, 200), dur_ms=130, amp=8000)
        return "error"
    finally:
        if spk is not None:
            spk.deinit()
        if sock is not None:
            sock.close()
        gc.collect()

def handle_http_once(srv, ip):
    try:
        cl, _ = srv.accept()
    except OSError:
        return
    try:
        cl.settimeout(3)
        req = cl.recv(2048)
        if not req:
            cl.close()
            return
        head, _, body = req.partition(b"\r\n\r\n")
        first_line = head.split(b"\r\n")[0].decode("utf-8", "ignore")
        parts = first_line.split(" ")
        method = parts[0] if len(parts) > 0 else ""
        path = parts[1] if len(parts) > 1 else ""

        if method == "GET" and path == "/health":
            res = {"ok": True, "ip": ip, "free_ram": gc.mem_free(), "voice": True, "wake": True}
            status = "200 OK"
        else:
            res = {"ok": False, "error": "use GET /health"}
            status = "404 Not Found"

        raw = json.dumps(res).encode("utf-8")
        hdr = (
            "HTTP/1.1 " + status + "\r\n"
            "Content-Type: application/json; charset=utf-8\r\n"
            "Content-Length: " + str(len(raw)) + "\r\n"
            "Connection: close\r\n\r\n"
        ).encode("utf-8")
        cl.sendall(hdr + raw)
    except Exception as e:
        print("[HTTP ERR]", repr(e))
    finally:
        cl.close()

def run_speaker(ip):
    addr = socket.getaddrinfo("0.0.0.0", 80)[0][-1]
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(addr)
    srv.listen(2)
    srv.settimeout(0.0)  # non-blocking

    btn = Pin(config.BUTTON_PIN, Pin.IN, Pin.PULL_UP)
    # Power TTP223 directly from GPIO9 (3.3V) and GPIO11 (GND); read active-high signal on GPIO10
    _touch_gnd = Pin(TOUCH_GND_PIN, Pin.OUT, value=0)
    _touch_vcc = Pin(TOUCH_VCC_PIN, Pin.OUT, value=1)
    touch = Pin(TOUCH_IO_PIN, Pin.IN, Pin.PULL_DOWN)
    time.sleep_ms(100)  # let TTP223 auto-calibrate on power-up

    gc.collect()
    rec_buf = bytearray(MAX_REC_BYTES)
    rec_mv = memoryview(rec_buf)
    preroll = [bytearray(CHUNK_BYTES) for _ in range(PREROLL_CHUNKS)]
    pre_idx = 0
    pre_filled = 0
    chunk = bytearray(CHUNK_BYTES)

    mic = open_mic()
    noise_floor = 240
    followup_until = 0
    http_tick = 0

    print("[READY] Say 'Окей Борис' / 'OK Boris' or hold BOOT | http://{}/health".format(ip))

    while True:
        # Poll HTTP health occasionally
        http_tick += 1
        if http_tick >= 6:
            http_tick = 0
            handle_http_once(srv, ip)

        # Check followup timeout
        in_followup = followup_until > 0 and time.ticks_diff(followup_until, time.ticks_ms()) > 0
        if followup_until > 0 and not in_followup:
            followup_until = 0
            set_led(0, 18, 0)

        # 1) Manual button / TTP223 touch: quick tap -> wake & listen (9s), hold -> push-to-talk
        if is_pressed(btn, touch):
            time.sleep_ms(35)
            if is_pressed(btn, touch):
                t_press = time.ticks_ms()
                set_led(0, 30, 45)
                play_chime_local((523, 784), dur_ms=70, amp=7000)
                drain_mic(mic, chunk)
                pos = 0
                while is_pressed(btn, touch) and pos + CHUNK_BYTES <= MAX_REC_BYTES:
                    n = mic.readinto(chunk)
                    if n > 0:
                        rec_mv[pos:pos + n] = chunk[:n]
                        pos += n
                held_ms = time.ticks_diff(time.ticks_ms(), t_press)
                if held_ms < 450 or pos < MIC_RATE * 4 // 4:
                    # Short tap: open 9s conversation window (just talk!)
                    print("[TOUCH] Short tap ({} ms) -> listening".format(held_ms))
                    followup_until = time.ticks_add(time.ticks_ms(), FOLLOWUP_WAIT_MS)
                    set_led(0, 30, 45)
                    pre_idx = 0
                    pre_filled = 0
                    continue
                set_led(35, 18, 0)
                play_chime_local((440,), dur_ms=65, amp=5500)
                action = send_voice(rec_mv[:pos], pos, "ptt", btn=btn, touch=touch)
                while is_pressed(btn, touch):
                    time.sleep_ms(20)
                drain_mic(mic, chunk)
                pre_idx = 0
                pre_filled = 0
                if action in ("listen", "speak"):
                    followup_until = time.ticks_add(time.ticks_ms(), FOLLOWUP_WAIT_MS)
                    set_led(0, 30, 45)
                else:
                    followup_until = 0
                    set_led(0, 18, 0)
                continue

        # 2) Continuous VAD listening for "OK Boris" (or followup question)
        n = mic.readinto(chunk)
        if n <= 0:
            continue
        e = chunk_energy(chunk, n)
        if in_followup:
            thresh = max(580, (noise_floor * 24) // 10)
        else:
            thresh = max(VAD_MIN_THRESH, (noise_floor * VAD_MULT_NUM) // VAD_MULT_DEN)

        if e < thresh:
            # Store in pre-roll ring buffer and gently adapt noise floor
            preroll[pre_idx][:n] = chunk[:n]
            pre_idx = (pre_idx + 1) % PREROLL_CHUNKS
            if pre_filled < PREROLL_CHUNKS:
                pre_filled += 1
            noise_floor = (noise_floor * 15 + e) // 16
            if noise_floor < 100:
                noise_floor = 100
            elif noise_floor > 600:
                noise_floor = 600
            continue

        # Speech detected! Copy pre-roll into rec_buf
        pos = 0
        start_i = (pre_idx - pre_filled) % PREROLL_CHUNKS
        for k in range(pre_filled):
            c_buf = preroll[(start_i + k) % PREROLL_CHUNKS]
            rec_mv[pos:pos + CHUNK_BYTES] = c_buf
            pos += CHUNK_BYTES
        rec_mv[pos:pos + n] = chunk[:n]
        pos += n
        pre_idx = 0
        pre_filled = 0

        if in_followup:
            set_led(0, 35, 50)
        else:
            set_led(10, 22, 28)  # subtle blue-green while capturing candidate phrase

        silent_chunks = 0
        speech_chunks = 1
        max_chunks = FOLLOWUP_MAX_CHUNKS if in_followup else WAKE_MAX_CHUNKS
        rec_chunks = 1

        while rec_chunks < max_chunks and pos + CHUNK_BYTES <= MAX_REC_BYTES:
            n2 = mic.readinto(chunk)
            if n2 <= 0:
                break
            rec_mv[pos:pos + n2] = chunk[:n2]
            pos += n2
            rec_chunks += 1
            e2 = chunk_energy(chunk, n2)
            if e2 >= (thresh * 3) // 4:
                silent_chunks = 0
                speech_chunks += 1
            else:
                silent_chunks += 1
                if silent_chunks >= (SILENCE_CHUNKS_FOLLOWUP if in_followup else SILENCE_CHUNKS_WAKE):
                    break

        # Ignore brief clicks/typing (< ~320 ms speech in wake mode, < ~200 ms in followup)
        if speech_chunks < (3 if in_followup else 5):
            set_led(0, 30, 45) if in_followup else set_led(0, 18, 0)
            continue

        mode = "followup" if in_followup else "wake"
        if in_followup:
            set_led(35, 18, 0)  # orange: thinking
        print("[VAD] mode={} chunks={} speech={} floor={} thresh={} bytes={}".format(
            mode, rec_chunks, speech_chunks, noise_floor, thresh, pos))

        action = send_voice(rec_mv[:pos], pos, mode, btn=btn, touch=touch)

        # If playback was stopped by button/touch, wait until finger is lifted so it doesn't re-trigger
        while is_pressed(btn, touch):
            time.sleep_ms(20)

        # Flush stale DMA audio captured during playback (no I2S re-init DC ramp)
        drain_mic(mic, chunk, 4)
        pre_idx = 0
        pre_filled = 0
        if action in ("listen", "speak"):
            # Stay in conversation mode for 9s after wake chime or Boris's reply
            followup_until = time.ticks_add(time.ticks_ms(), FOLLOWUP_WAIT_MS)
            set_led(0, 30, 45)  # cyan: listening for your next phrase
        else:
            followup_until = 0
            set_led(0, 18, 0)

ip = connect_wifi()
if ip:
    run_speaker(ip)
