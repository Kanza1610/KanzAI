"""
Layanan Audio AI Multi-Engine:
1. Audio to Text (Speech-to-Text via Groq Whisper + ffmpeg compression + SRT export)
2. Text to Audio (Edge Neural TTS + gTTS, dapat dipilih di UI dengan failover otomatis)
"""
import os
import subprocess
import uuid
from pathlib import Path
from typing import Any

import edge_tts
import httpx
from gtts import gTTS

import config
from services import provider_manager as pm

AVAILABLE_VOICES: list[dict[str, str]] = [
    {"id": "id-ID-GadisNeural", "label": "Indonesia — Gadis (Perempuan)", "lang": "id"},
    {"id": "id-ID-ArdiNeural", "label": "Indonesia — Ardi (Laki-laki)", "lang": "id"},
    {"id": "en-US-AriaNeural", "label": "English (US) — Aria (Female)", "lang": "en"},
    {"id": "en-US-GuyNeural", "label": "English (US) — Guy (Male)", "lang": "en"},
    {"id": "en-GB-SoniaNeural", "label": "English (UK) — Sonia (Female)", "lang": "en"},
    {"id": "ja-JP-NanamiNeural", "label": "Japanese — Nanami (日本語)", "lang": "ja"},
    {"id": "ko-KR-SunHiNeural", "label": "Korean — Sun-Hi (한국어)", "lang": "ko"},
    {"id": "zh-CN-XiaoxiaoNeural", "label": "Mandarin — Xiaoxiao (中文)", "lang": "zh-cn"},
    {"id": "ar-SA-ZariyahNeural", "label": "Arabic — Zariyah (العربية)", "lang": "ar"},
    {"id": "fr-FR-DeniseNeural", "label": "French — Denise (Français)", "lang": "fr"},
    {"id": "de-DE-KatjaNeural", "label": "German — Katja (Deutsch)", "lang": "de"},
    {"id": "es-ES-ElviraNeural", "label": "Spanish — Elvira (Español)", "lang": "es"},
]

VOICE_LANG_MAP = {v["id"]: v["lang"] for v in AVAILABLE_VOICES}


def fmt_waktu(detik: float) -> str:
    m, s = divmod(int(detik or 0), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def _fmt_srt_time(detik: float) -> str:
    ms = int(round((detik - int(detik)) * 1000))
    total = int(detik or 0)
    m, s = divmod(total, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_segments(segmen: list[tuple[float, float, str]]) -> tuple[str, str, str]:
    baris, polos, srt_lines = [], [], []
    idx = 1
    for start, end, teks in segmen:
        teks = (teks or "").strip()
        if not teks:
            continue
        baris.append(f"[{fmt_waktu(start)} - {fmt_waktu(end)}] {teks}")
        polos.append(teks)
        srt_lines.append(f"{idx}\n{_fmt_srt_time(start)} --> {_fmt_srt_time(end)}\n{teks}\n")
        idx += 1
    return "\n".join(baris), " ".join(polos), "\n".join(srt_lines)


def compress_audio(path: str) -> str:
    out = path + ".kecil.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            path,
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-b:a",
            "32k",
            out,
        ],
        check=True,
    )
    return out


async def transcribe_audio(path: str, bahasa: str = "id") -> dict[str, Any]:
    groq = pm.get_provider("groq")
    stt_key = groq["api_key"] or config.STT_API_KEY
    stt_base = groq["base_url"] or config.STT_BASE_URL
    if not stt_key:
        raise RuntimeError(
            "API key Groq belum diisi. Tambahkan di menu Provider API atau file .env."
        )

    send_path = path
    ext = Path(path).suffix.lower()
    needs_convert = (
        os.path.getsize(path) > config.STT_MAX_MB * 1024 * 1024
        or ext in {".mp4", ".webm", ".aac"}
    )
    if needs_convert:
        try:
            send_path = compress_audio(path)
        except Exception:
            send_path = path

    if os.path.getsize(send_path) > config.STT_MAX_MB * 1024 * 1024:
        if send_path != path and os.path.exists(send_path):
            os.remove(send_path)
        raise RuntimeError("Ukuran audio masih melebihi batas upload API (24 MB).")

    data: dict[str, str] = {"model": config.STT_MODEL, "response_format": "verbose_json"}
    if bahasa:
        data["language"] = bahasa

    try:
        async with httpx.AsyncClient(timeout=600) as client:
            with open(send_path, "rb") as f:
                resp = await client.post(
                    f"{stt_base}/audio/transcriptions",
                    headers={"Authorization": f"Bearer {stt_key}"},
                    data=data,
                    files={"file": (Path(send_path).name, f)},
                )
        if resp.status_code != 200:
            raise RuntimeError(f"API STT error {resp.status_code}: {resp.text[:300]}")
        result = resp.json()
    finally:
        if send_path != path and os.path.exists(send_path):
            os.remove(send_path)

    segs = result.get("segments") or []
    if segs:
        segmen = [(float(s.get("start", 0)), float(s.get("end", 0)), str(s.get("text", ""))) for s in segs]
    else:
        segmen = [(0.0, float(result.get("duration", 0)), str(result.get("text", "")))]

    transkrip_ts, transkrip_polos, srt_text = format_segments(segmen)
    return {
        "segmen": segmen,
        "transkrip": transkrip_ts,
        "teks_polos": transkrip_polos,
        "srt": srt_text,
        "bahasa_terdeteksi": result.get("language") or bahasa or "-",
        "durasi_detik": float(result.get("duration") or 0),
        "durasi_audio": fmt_waktu(float(result.get("duration") or 0)),
        "jumlah_segmen": len(segmen),
        "model": config.STT_MODEL,
    }


async def synthesize_speech(
    text: str,
    voice: str = "",
    rate: int = 0,
    pitch: int = 0,
    engine: str = "auto",
) -> dict[str, Any]:
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("Teks tidak boleh kosong.")
    if len(clean_text) > 4000:
        clean_text = clean_text[:4000]

    chosen_voice = voice if voice in VOICE_LANG_MAP else config.TTS_DEFAULT_VOICE
    lang_code = VOICE_LANG_MAP.get(chosen_voice, "id")
    rate_str = f"{rate:+d}%"
    pitch_str = f"{pitch:+d}Hz"

    filename = f"tts_{uuid.uuid4().hex[:10]}.mp3"
    out_path = config.MEDIA_DIR / filename

    req_engine = (engine or "auto").lower().strip()
    if req_engine == "auto":
        req_engine = "gtts" if config.TTS_PROVIDER == "gtts" else "edge"

    engine_used = "edge-tts (Neural)"
    if req_engine == "edge":
        try:
            communicate = edge_tts.Communicate(
                clean_text,
                voice=chosen_voice,
                rate=rate_str,
                pitch=pitch_str,
            )
            await communicate.save(str(out_path))
            if not out_path.exists() or out_path.stat().st_size == 0:
                raise RuntimeError("File audio kosong dari edge-tts.")
        except Exception:
            engine_used = "gTTS (Fallback)"
            tts = gTTS(text=clean_text, lang=lang_code, slow=(rate <= -20))
            tts.save(str(out_path))
    else:
        engine_used = "gTTS"
        tts = gTTS(text=clean_text, lang=lang_code, slow=(rate <= -20))
        tts.save(str(out_path))

    return {
        "filename": filename,
        "audio_url": f"/media/{filename}",
        "voice": chosen_voice,
        "engine": engine_used,
        "size_kb": round(out_path.stat().st_size / 1024, 1),
        "char_count": len(clean_text),
    }
