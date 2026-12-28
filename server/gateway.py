#!/usr/bin/env python3
"""Server-side Smart Speaker Voice Gateway (runs on agnt-p-app03 next to Open WebUI).
Features:
- Multi-device routing via X-Device-Id -> devices.json (each speaker has its own OI user/API key/session)
- Local faster-whisper wake-word detection ('Окей Борис' / 'OK Boris')
- Stop-phrase handling ('Борис хватит', 'хватит', 'стоп', 'отбой', 'пока') -> X-Action: stop
- Streaming LLM (Open WebUI boris-v20 + MCP) -> sentence-by-sentence parallel TTS -> streamed 24kHz PCM to ESP32
- Automatic OI chat persistence with configurable inactivity TTL (default 60s)
"""
import array
import io
import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


BASE_DIR = Path(__file__).resolve().parent
load_env(BASE_DIR / ".env")

HOST = os.environ.get("GATEWAY_HOST", "0.0.0.0")
PORT = int(os.environ.get("GATEWAY_PORT", "8765"))
OI_URL = os.environ.get("OI_URL", "http://127.0.0.1:8080").rstrip("/")
LITELLM_BASE = os.environ.get("LITELLM_API_BASE", "http://llm-gateway:4000/v1").rstrip("/")
LITELLM_KEY = os.environ["LITELLM_API_KEY"].strip()
STT_MODEL = os.environ.get("STT_MODEL", "routerai/whisper-large-v3-turbo")
TTS_MODEL = os.environ.get("TTS_MODEL", "routerai/gemini-3.8-flash-lite-tts")
TTS_VOICE = os.environ.get("TTS_VOICE", "Puck")
TTS_SAMPLE_RATE = 24000
WAKE_MODEL_NAME = os.environ.get("WAKE_MODEL", "tiny")
SESSION_TTL_S = int(os.environ.get("SESSION_TTL_S", "60"))
MAX_HISTORY_TURNS = int(os.environ.get("MAX_HISTORY_TURNS", "8"))
DEFAULT_DEVICE_ID = os.environ.get("DEFAULT_DEVICE_ID", "kolonka-1")
OI_TOOL_IDS = [x.strip() for x in os.environ.get("OI_TOOL_IDS", "").split(",") if x.strip()]

SPEAKER_SYSTEM_HINT = (
    "КОНТЕКСТ УСТРОЙСТВА: этот запрос пришёл с умной голосовой колонки (ESP32-S3), "
    "стоящей в офисе на столе. Твой ответ будет сразу озвучен вслух через синтезатор речи (TTS).\n"
    "ПРАВИЛА ОТВЕТА ДЛЯ ГОЛОСОВОЙ КОЛОНКИ:\n"
    "1. Отвечай строго простым разговорным текстом — НИКАКОГО markdown (без звёздочек, решёток, списков, таблиц, ссылок, бэктиков и эмодзи).\n"
    "2. Будь кратким и по делу: 1–3 коротких предложения, если пользователь явно не попросил подробный разбор.\n"
    "3. Избегай длинных URL, путей файлов и сырых ID; цифры и термины формулируй удобно на слух.\n"
    "4. Если вызвал инструмент и получил много данных — выжми главную суть голосом и предложи уточнить детали.\n"
    "5. НИКОГДА не выводи в ответе сырые XML/DSML-теги вызова инструментов (<DSML>, invoke, parameter). "
    "На общие вопросы вроде «расскажи про себя» или «как дела» отвечай сразу своими словами."
)

WAKE_RE = re.compile(
    r"(?:^|[\s,.!?«»\"-])"
    r"(?:"
    r"(?:(?:о\s*к(?:ей|эй)?|ok(?:ay)?|эй|хэй|hey|привет|слушай|алло)[\s,.-]+)?(?:[а-яa-z]{0,3}(?:борис|boris|барис|baris|борез|бурис)\w*|боря\w*)"
    r"|"
    r"(?:о\s*к(?:ей|эй)?|ok(?:ay)?)[\s,.-]+(?:worries|buddies|morris|burris|porris|foris|болез\w*)"
    r")"
    r"(?:[\s,.!?«»\"-]+|$)",
    re.IGNORECASE,
)

WAKE_PREFIX_RE = re.compile(
    r"^\s*(?:"
    r"(?:(?:о\s*к(?:ей|эй)?|ok(?:ay)?|эй|хэй|hey|привет|слушай|алло)[\s,.-]+)?(?:[а-яa-z]{0,3}(?:борис|boris|барис|baris|борез|бурис)\w*|боря\w*)"
    r"|"
    r"(?:о\s*к(?:ей|эй)?|ok(?:ay)?)[\s,.-]+(?:worries|buddies|morris|burris|porris|foris|болез\w*)"
    r")[\s,.!?:;-]*",
    re.IGNORECASE,
)

STOP_WORDS_RE = re.compile(
    r"(?:^|[\s,.!?-])(?:с?хватит|стоп|stop|отбой|тихо|замолчи|достаточно|отмена|до\s+свидания)(?:[\s,.!?-]|$)",
    re.IGNORECASE,
)

def is_stop_phrase(text: str) -> bool:
    t = (text or "").strip()
    if not t:
        return False
    words = re.findall(r"[а-яёa-z0-9]+", t.lower())
    if not words or len(words) > 4:
        return False
    if STOP_WORDS_RE.search(t):
        return True
    return words in (["пока"], ["борис", "пока"], ["ладно", "пока"], ["всё", "пока"], ["все", "пока"])

SMALLTALK_RE = re.compile(
    r"^\s*(?:(?:привет|здорова|здорово|хай|добрый\s+(?:день|вечер|утро)|здравствуй\w*|борис|окей|слушай|без\s+привет\w*|как\s+дела|как\s+ты|как\s+жизнь|что\s+нового|кто\s+ты|расскажи\s+(?:мне\s+)?про\s+себя|что\s+ты\s+умеешь|спасибо|молодец|класс|супер|отлично|круто|ок|хорошо|понятно)[\s,.!?-]*)+$",
    re.IGNORECASE,
)


def make_chime(notes: list[tuple[float, float, float, float]], dur_s: float = 0.50,
               tail_s: float = 0.10, rate: int = TTS_SAMPLE_RATE, volume: float = 0.45) -> bytes:
    total = int(rate * dur_s)
    buf = [0.0] * total
    for start_s, freq, decay_s, gain in notes:
        i0 = int(start_s * rate)
        n_len = int((decay_s + 0.05) * rate)
        attack = max(1, int(0.008 * rate))
        for k in range(n_len):
            idx = i0 + k
            if idx >= total:
                break
            t = k / rate
            env = (k / attack) if k < attack else math.exp(-t / (decay_s * 0.35))
            val = (math.sin(2.0 * math.pi * freq * t) + 0.22 * math.sin(4.0 * math.pi * freq * t)) * env * gain
            buf[idx] += val
    out = array.array("h", (0,)) * total
    scale = 32767.0 * volume / 1.4
    for i, x in enumerate(buf):
        v = int(x * scale)
        out[i] = 32767 if v > 32767 else (-32768 if v < -32768 else v)
    return out.tobytes() + (b"\x00" * int(rate * 2 * tail_s))


WAKE_CHIME_PCM = make_chime([(0.00, 523.25, 0.26, 1.0), (0.11, 783.99, 0.35, 0.9)], dur_s=0.48, tail_s=0.10)
STOP_CHIME_PCM = make_chime([(0.00, 659.25, 0.22, 0.9), (0.11, 440.00, 0.30, 0.8)], dur_s=0.44, tail_s=0.15)
TRAILING_SILENCE_PCM = b"\x00" * int(TTS_SAMPLE_RATE * 2 * 0.45)


def pcm32_to_pcm16(pcm32: bytes) -> bytes:
    rem = len(pcm32) % 4
    if rem:
        pcm32 = pcm32[:-rem]
    if not pcm32:
        return b""
    s32 = np.frombuffer(pcm32, dtype=np.int32)
    s16 = np.clip(s32 >> 14, -32768, 32767).astype(np.int16)
    return s16.tobytes()


def pcm_rms(pcm16: bytes) -> float:
    if len(pcm16) < 4:
        return 0.0
    raw = np.frombuffer(pcm16[:len(pcm16) - (len(pcm16) % 2)], dtype=np.int16).astype(np.float32)
    raw = raw - float(raw.mean())
    return float(np.sqrt(np.mean(raw * raw)))


def normalize_pcm16(pcm16: bytes) -> bytes:
    if len(pcm16) < 4:
        return pcm16
    raw = np.frombuffer(pcm16[:len(pcm16) - (len(pcm16) % 2)], dtype=np.int16).astype(np.float32)
    raw = raw - float(raw.mean())
    peak = float(np.max(np.abs(raw)))
    if peak > 200.0:
        gain = min(16.0, 24000.0 / peak)
        if abs(gain - 1.0) > 0.15:
            raw = raw * gain
    return np.clip(raw, -32768, 32767).astype(np.int16).tobytes()


_WAKE_LOCK = threading.Lock()
_WAKE_MODEL = WhisperModel(WAKE_MODEL_NAME, device="cpu", compute_type="int8", cpu_threads=4)
print(f"[GATEWAY] Loaded faster-whisper '{WAKE_MODEL_NAME}' (cpu int8)", flush=True)


def wake_detect_local(pcm16_16k: bytes) -> tuple[bool, str, str]:
    if len(pcm16_16k) < 6400 or pcm_rms(pcm16_16k) < 350.0:
        return False, "", ""
    clean = normalize_pcm16(pcm16_16k)
    audio = np.frombuffer(clean, dtype=np.int16).astype(np.float32) / 32768.0
    with _WAKE_LOCK:
        segs_iter, _ = _WAKE_MODEL.transcribe(
            audio,
            language="ru",
            beam_size=1,
            condition_on_previous_text=False,
            no_speech_threshold=0.55,
        )
        segs = list(segs_iter)
    if not segs or all((s.no_speech_prob or 0.0) > 0.6 for s in segs):
        return False, "", ""
    text = " ".join((s.text or "").strip() for s in segs).strip()
    m = WAKE_RE.search(text)
    if not m:
        return False, text, ""
    rem = WAKE_PREFIX_RE.sub("", text[m.start():]).strip()
    return True, text, rem


def fast_stop_detect_local(pcm16_16k: bytes) -> tuple[bool, str]:
    """Fast local faster-whisper check (~300ms) for short stop phrases in followup mode before cloud STT."""
    if len(pcm16_16k) < 6400 or len(pcm16_16k) > 16000 * 2 * 2.6:
        return False, ""
    clean = normalize_pcm16(pcm16_16k)
    audio = np.frombuffer(clean, dtype=np.int16).astype(np.float32) / 32768.0
    with _WAKE_LOCK:
        segs_iter, _ = _WAKE_MODEL.transcribe(
            audio,
            language="ru",
            beam_size=1,
            condition_on_previous_text=False,
            no_speech_threshold=0.55,
        )
        segs = list(segs_iter)
    if not segs or all((s.no_speech_prob or 0.0) > 0.6 for s in segs):
        return False, ""
    text = " ".join((s.text or "").strip() for s in segs).strip()
    return is_stop_phrase(text), text


def stt_transcribe(pcm16_16k: bytes, sample_rate: int = 16000) -> str:
    clean_pcm = normalize_pcm16(pcm16_16k)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(clean_pcm)
    wav_bytes = buf.getvalue()

    boundary = "----BKSpeakerBoundary9f8a7b"
    mp_body = b"".join([
        f'--{boundary}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{STT_MODEL}\r\n'.encode(),
        f'--{boundary}\r\nContent-Disposition: form-data; name="language"\r\n\r\nru\r\n'.encode(),
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="mic.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode(),
        wav_bytes,
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    req = urllib.request.Request(
        f"{LITELLM_BASE}/audio/transcriptions",
        data=mp_body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": f"Bearer {LITELLM_KEY}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return (data.get("text") or "").strip()


def clean_for_tts(text: str) -> str:
    clean = re.sub(r"<[｜|].*?calls>", "", text, flags=re.S)
    clean = re.split(r"\n\s*Источники\s*:", clean, maxsplit=1)[0]
    clean = re.sub(r"https?://\S+", "", clean)
    clean = re.sub(r"\[\d+\]", "", clean)
    clean = re.sub(r"[*`_#]+", "", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def tts_synthesize(text: str, volume: float = 0.75) -> bytes:
    clean = clean_for_tts(text)
    if not clean:
        return b""
    body = json.dumps({
        "model": TTS_MODEL,
        "input": clean,
        "voice": TTS_VOICE,
        "response_format": "pcm",
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{LITELLM_BASE}/audio/speech",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {LITELLM_KEY}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        pcm = resp.read()
    if volume != 1.0 and len(pcm) >= 2:
        raw = np.frombuffer(pcm[:len(pcm) - (len(pcm) % 2)], dtype=np.int16).astype(np.float32)
        pcm = np.clip(raw * volume, -32768, 32767).astype(np.int16).tobytes()
    return pcm


def is_hallucination(transcript: str) -> bool:
    low = re.sub(r"[^\wа-яё ]+", "", (transcript or "").lower()).strip()
    if not low or len(low) < 2:
        return True
    if any(p in low for p in ("продолжение следует", "субтитры ", "спасибо за просмотр", "подписывайтесь на канал", "редактор субтитров")):
        return True
    return low in ("а", "и", "угу", "мм", "хм", "спасибо")


class OISessionManager:
    def __init__(self, device_id: str, base_url: str, api_key: str, model: str, speaker_name: str, ttl_s: int = 60):
        self.device_id = device_id
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.speaker_name = speaker_name
        self.ttl_s = ttl_s
        self._lock = threading.Lock()
        self.chat_id: str | None = None
        self.last_active: float = 0.0
        self.chat_obj: dict | None = None
        self.llm_history: list[dict] = []

    def _oi_req(self, method: str, path: str, payload: dict | None = None, timeout: int = 90) -> dict:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method=method,
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _maybe_expire(self, now: float) -> bool:
        if self.chat_id and (now - self.last_active) >= self.ttl_s:
            self.chat_id = None
            self.chat_obj = None
            self.llm_history = []
            return True
        return False

    def _stream_llm(self, messages: list[dict], use_tools: bool):
        payload: dict = {
            "model": self.model,
            "messages": messages,
            "features": {"memory": False},
            "stream": True,
        }
        if use_tools and OI_TOOL_IDS:
            payload["tool_ids"] = OI_TOOL_IDS
            payload["params"] = {"function_calling": "legacy"}
        else:
            payload["tool_ids"] = []
        req = urllib.request.Request(
            f"{self.base_url}/api/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", "replace").strip()
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                try:
                    d = json.loads(line[6:])
                    delta = (d.get("choices") or [{}])[0].get("delta", {}).get("content")
                    if delta:
                        yield delta
                except Exception:
                    continue

    def stream_sentences(self, text: str):
        """Yield clean spoken sentences as Boris streams them, and record the turn to OI chat at the end."""
        now = time.time()
        with self._lock:
            if self._maybe_expire(now):
                print(f"[OI:{self.device_id}] Session expired (>={self.ttl_s}s), new chat", flush=True)
            history_snapshot = list(self.llm_history[-(MAX_HISTORY_TURNS * 2):])

        messages = [{"role": "system", "content": SPEAKER_SYSTEM_HINT}]
        messages.extend(history_snapshot)
        messages.append({"role": "user", "content": text})

        full_raw = []
        yielded_any = False
        sent_split_re = re.compile(r"(?<=[.!?])\s+|\n+")

        tool_plan = (False,) if SMALLTALK_RE.match(text) else (True, False)
        for use_tools in tool_plan:
            full_raw.clear()
            buf = ""
            in_dsml = False
            stop_sources = False
            for delta in self._stream_llm(messages, use_tools=use_tools):
                full_raw.append(delta)
                if stop_sources:
                    continue
                buf += delta
                if "<｜DSML" in buf or "<|DSML" in buf:
                    in_dsml = True
                if in_dsml:
                    if "calls>" in buf:
                        buf = re.sub(r"<[｜|].*?calls>", "", buf, flags=re.S)
                        in_dsml = False
                    else:
                        continue
                if re.search(r"\n\s*Источники\s*:", buf):
                    buf = re.split(r"\n\s*Источники\s*:", buf, maxsplit=1)[0]
                    stop_sources = True
                parts = sent_split_re.split(buf)
                while len(parts) > 1:
                    cand = clean_for_tts(parts.pop(0))
                    if len(cand) >= 12:
                        yielded_any = True
                        yield cand
                    else:
                        parts[0] = (cand + " " + parts[0]).strip()
                buf = parts[0]

            tail = clean_for_tts(buf)
            if tail:
                yielded_any = True
                yield tail

            if yielded_any:
                break
            print(f"[OI:{self.device_id}] Empty/DSML-only reply with tools, retrying without tools", flush=True)

        full_reply = "".join(full_raw).strip()
        if not yielded_any:
            fallback = "Я Борис, голосовой ассистент. Чем помочь?"
            full_reply = fallback
            yield fallback

        ts = int(time.time())
        threading.Thread(target=self._record_turn, args=(text, full_reply, ts), daemon=True).start()

    def _record_turn(self, user_text: str, assistant_text: str, ts: int) -> None:
        with self._lock:
            self._maybe_expire(time.time())
            self.llm_history.append({"role": "user", "content": user_text})
            self.llm_history.append({"role": "assistant", "content": assistant_text})
            if len(self.llm_history) > MAX_HISTORY_TURNS * 2:
                self.llm_history = self.llm_history[-(MAX_HISTORY_TURNS * 2):]
            self.last_active = time.time()
            try:
                self._sync_oi_chat(user_text, assistant_text, ts)
            except Exception as e:
                print(f"[OI:{self.device_id} CHAT SYNC ERR] {e!r}", flush=True)

    def _sync_oi_chat(self, user_text: str, assistant_text: str, ts: int) -> None:
        u_id = str(uuid.uuid4())
        a_id = str(uuid.uuid4())
        if self.chat_id is None or self.chat_obj is None:
            u_msg = {"id": u_id, "parentId": None, "childrenIds": [a_id], "role": "user", "content": user_text, "timestamp": ts, "models": [self.model]}
            a_msg = {"id": a_id, "parentId": u_id, "childrenIds": [], "role": "assistant", "content": assistant_text, "timestamp": ts, "model": self.model, "modelName": self.model, "done": True}
            title = f"{self.speaker_name} · {time.strftime('%d.%m %H:%M', time.localtime(ts))}"
            self.chat_obj = {
                "id": "", "title": title, "models": [self.model], "params": {},
                "history": {"messages": {u_id: u_msg, a_id: a_msg}, "currentId": a_id},
                "messages": [u_msg, a_msg], "tags": ["bk-speaker", self.device_id], "timestamp": ts * 1000,
            }
            created = self._oi_req("POST", "/api/v1/chats/new", {"chat": self.chat_obj}, timeout=20)
            self.chat_id = created["id"]
            print(f"[OI:{self.device_id}] Created chat {self.chat_id} ({title})", flush=True)
        else:
            prev_id = self.chat_obj["history"]["currentId"]
            if prev_id and prev_id in self.chat_obj["history"]["messages"]:
                self.chat_obj["history"]["messages"][prev_id]["childrenIds"].append(u_id)
            u_msg = {"id": u_id, "parentId": prev_id, "childrenIds": [a_id], "role": "user", "content": user_text, "timestamp": ts, "models": [self.model]}
            a_msg = {"id": a_id, "parentId": u_id, "childrenIds": [], "role": "assistant", "content": assistant_text, "timestamp": ts, "model": self.model, "modelName": self.model, "done": True}
            self.chat_obj["history"]["messages"][u_id] = u_msg
            self.chat_obj["history"]["messages"][a_id] = a_msg
            self.chat_obj["history"]["currentId"] = a_id
            self.chat_obj["messages"].extend([u_msg, a_msg])
            self._oi_req("POST", f"/api/v1/chats/{self.chat_id}", {"chat": self.chat_obj}, timeout=20)


def load_devices() -> dict[str, OISessionManager]:
    cfg = json.loads((BASE_DIR / "devices.json").read_text(encoding="utf-8"))
    out = {}
    for dev_id, info in cfg.items():
        out[dev_id] = OISessionManager(
            device_id=dev_id,
            base_url=OI_URL,
            api_key=info["oi_api_key"],
            model=info.get("model", "boris-v20"),
            speaker_name=info.get("name", dev_id),
            ttl_s=SESSION_TTL_S,
        )
    return out


DEVICES = load_devices()
TTS_POOL = ThreadPoolExecutor(max_workers=3)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send_json(self, code: int, obj: dict) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)

    def _send_pcm(self, pcm: bytes, action: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(pcm)))
        self.send_header("X-Sample-Rate", str(TTS_SAMPLE_RATE))
        self.send_header("X-Action", action)
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(pcm)

    def _send_204(self) -> None:
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {
                "ok": True,
                "service": "bk-speaker-gateway",
                "host": "agnt-p-app03",
                "oi_url": OI_URL,
                "tts_voice": TTS_VOICE,
                "session_ttl_s": SESSION_TTL_S,
                "devices": {k: {"name": v.speaker_name, "model": v.model, "chat_id": v.chat_id} for k, v in DEVICES.items()},
            })
            return
        self._send_json(404, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length) if length > 0 else b""

        if self.path != "/voice":
            self._send_json(404, {"ok": False, "error": "not found"})
            return

        t0 = time.monotonic()
        dev_id = (self.headers.get("X-Device-Id") or DEFAULT_DEVICE_ID).strip()
        session = DEVICES.get(dev_id) or DEVICES[DEFAULT_DEVICE_ID]
        in_rate = int(self.headers.get("X-Sample-Rate", "16000"))
        in_bits = int(self.headers.get("X-Bits", "16"))
        mode = (self.headers.get("X-Mode", "ptt") or "ptt").strip().lower()
        dur_s = len(raw_body) / float(4 if in_bits == 32 else 2) / max(in_rate, 1)

        try:
            pcm16 = pcm32_to_pcm16(raw_body) if in_bits == 32 else raw_body

            if mode == "wake":
                t_w0 = time.monotonic()
                matched, wake_text, wake_rem = wake_detect_local(pcm16)
                w_ms = int((time.monotonic() - t_w0) * 1000)
                if not matched:
                    if wake_text:
                        print(f"[WAKE MISS:{dev_id}] in={dur_s:.1f}s ({w_ms}ms) text={wake_text!r}", flush=True)
                    self._send_204()
                    return
                if is_stop_phrase(wake_rem):
                    print(f"[STOP:{dev_id}] wake_text={wake_text!r}", flush=True)
                    self._send_pcm(STOP_CHIME_PCM, "stop")
                    return
                if len(wake_rem) < 5:
                    print(f"[WAKE HIT->LISTEN:{dev_id}] in={dur_s:.1f}s ({w_ms}ms) text={wake_text!r}", flush=True)
                    self._send_pcm(WAKE_CHIME_PCM, "listen")
                    return
                t_stt0 = time.monotonic()
                full_q = stt_transcribe(pcm16, sample_rate=in_rate)
                stt_ms = int((time.monotonic() - t_stt0) * 1000)
                if not WAKE_RE.search(full_q):
                    print(f"[WAKE FALSE+:{dev_id}] tiny={wake_text!r} turbo={full_q!r}", flush=True)
                    self._send_204()
                    return
                transcript = WAKE_PREFIX_RE.sub("", full_q).strip()
                if is_stop_phrase(transcript):
                    print(f"[STOP:{dev_id}] turbo={full_q!r}", flush=True)
                    self._send_pcm(STOP_CHIME_PCM, "stop")
                    return
                if len(transcript) < 3:
                    print(f"[WAKE HIT->LISTEN:{dev_id}] turbo={full_q!r}", flush=True)
                    self._send_pcm(WAKE_CHIME_PCM, "listen")
                    return
            else:
                if mode == "followup":
                    if pcm_rms(pcm16) < 480.0:
                        self._send_204()
                        return
                    t_s0 = time.monotonic()
                    is_stop_fast, fast_txt = fast_stop_detect_local(pcm16)
                    if is_stop_fast:
                        print(f"[STOP-FAST:{dev_id}] ({int((time.monotonic()-t_s0)*1000)}ms) text={fast_txt!r}", flush=True)
                        self._send_pcm(STOP_CHIME_PCM, "stop")
                        return
                t_stt0 = time.monotonic()
                transcript = stt_transcribe(pcm16, sample_rate=in_rate)
                stt_ms = int((time.monotonic() - t_stt0) * 1000)
                if is_stop_phrase(transcript or ""):
                    print(f"[STOP:{dev_id}] followup={transcript!r}", flush=True)
                    self._send_pcm(STOP_CHIME_PCM, "stop")
                    return
                if is_hallucination(transcript):
                    if mode == "followup":
                        print(f"[FOLLOWUP SILENCE:{dev_id}] raw={transcript!r} -> 204", flush=True)
                        self._send_204()
                        return
                    self._send_pcm(tts_synthesize("Я не расслышал, повтори пожалуйста.") + TRAILING_SILENCE_PCM, "speak")
                    return

            # Stream response: send HTTP headers immediately (raw PCM until close)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("X-Sample-Rate", str(TTS_SAMPLE_RATE))
            self.send_header("X-Action", "speak")
            self.send_header("Connection", "close")
            self.end_headers()

            total_bytes = 0
            if mode == "wake":
                self.wfile.write(WAKE_CHIME_PCM)
                self.wfile.flush()
                total_bytes += len(WAKE_CHIME_PCM)

            futures = []
            sentences_logged = []
            t_first_audio = None

            def flush_ready(force_all: bool = False):
                nonlocal total_bytes, t_first_audio
                while futures and (force_all or futures[0].done()):
                    fut = futures.pop(0)
                    pcm_chunk = fut.result()
                    if pcm_chunk:
                        if t_first_audio is None:
                            t_first_audio = time.monotonic()
                        self.wfile.write(pcm_chunk)
                        self.wfile.flush()
                        total_bytes += len(pcm_chunk)

            for sent in session.stream_sentences(transcript):
                sentences_logged.append(sent)
                futures.append(TTS_POOL.submit(tts_synthesize, sent))
                flush_ready(force_all=False)
                if len(futures) >= 2:
                    pcm_chunk = futures.pop(0).result()
                    if pcm_chunk:
                        if t_first_audio is None:
                            t_first_audio = time.monotonic()
                        self.wfile.write(pcm_chunk)
                        self.wfile.flush()
                        total_bytes += len(pcm_chunk)

            flush_ready(force_all=True)
            self.wfile.write(TRAILING_SILENCE_PCM)
            self.wfile.flush()
            total_bytes += len(TRAILING_SILENCE_PCM)

            ttfa_ms = int((t_first_audio - t0) * 1000) if t_first_audio else -1
            total_ms = int((time.monotonic() - t0) * 1000)
            print(
                f"[VOICE:{dev_id}:{mode}] in={dur_s:.1f}s stt={stt_ms}ms ttfa={ttfa_ms}ms total={total_ms}ms "
                f"sents={len(sentences_logged)} out={total_bytes}B | Q={transcript!r} | A={' '.join(sentences_logged)!r}",
                flush=True,
            )
        except BrokenPipeError:
            print(f"[VOICE:{dev_id}] Client aborted playback (barge-in/stop)", flush=True)
        except Exception as e:
            print(f"[VOICE ERR:{dev_id}] {e!r}", flush=True)
            try:
                self._send_json(500, {"ok": False, "error": str(e)})
            except Exception:
                pass


if __name__ == "__main__":
    with _WAKE_LOCK:
        list(_WAKE_MODEL.transcribe(np.zeros(16000, dtype=np.float32), language="ru", beam_size=1)[0])
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"[GATEWAY] Listening on http://{HOST}:{PORT} | OI={OI_URL} | devices={list(DEVICES.keys())}", flush=True)
    srv.serve_forever()
