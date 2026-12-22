"""
KanzAI — Aplikasi Multimodal AI Multi-Provider Berbasis Cloud & Docker (v1.2.0)
Tugas Proyek Akhir Cloud Computing 2026
Oleh: Elbha Aulia Kanza Prathista (23670114)

Fitur Utama:
  1. Chatbot LLM (SSE Streaming + Lampiran PDF/Dokumen + Multi-Provider Failover)
  2. Audio to Text & Notulen Rapat Otomatis (Groq Whisper + Map-Reduce LLM)
  3. Text to Audio (Edge Neural TTS + gTTS)
  4. Translate Multi Language (16+ Bahasa)
  5. Image to Text (Vision OCR, Deskripsi, Analisis, Visual QA)
  6. Text to Image (Pollinations + Hugging Face FLUX.1 + Prompt Enhancer)
  7. Auto Caption (Video Auto Subtitle .srt/.vtt/burn-in .mp4 + Caption Sosmed)
  8. Arena Model (Perbandingan paralel Groq vs Gemini vs OpenRouter)
  + Keamanan (Fernet Key Encryption, Admin PIN opsional, Rate Limiter per-IP)
  + Cloud Ready (Dynamic PORT, Nginx Horizontal Scaling, CI/CD, Monitor)
"""
import asyncio
import io
import json
import os
import platform
import shutil
import tempfile
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import psutil
from fastapi import FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pypdf import PdfReader

import config
import database as db
from services import audio_service, image_service, llm_service, security, video_service
from services import provider_manager as pm

APP_START_TIME = time.time()
HOSTNAME = platform.node()
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
SAMPLE_AUDIO_CANDIDATES = [
    BASE_DIR / "contoh" / "rapat-contoh.mp3",
    BASE_DIR.parent / "contoh" / "rapat-contoh.mp3",
]

SUPPORTED_LANGUAGES = [
    "Auto-detect",
    "Bahasa Indonesia",
    "English",
    "Bahasa Jawa",
    "Bahasa Sunda",
    "Japanese (日本語)",
    "Korean (한국어)",
    "Mandarin Chinese (中文)",
    "Arabic (العربية)",
    "French (Français)",
    "German (Deutsch)",
    "Spanish (Español)",
    "Portuguese (Português)",
    "Russian (Русский)",
    "Thai (ไทย)",
    "Vietnamese (Tiếng Việt)",
]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    db.migrate_encrypt_provider_keys()
    yield


app = FastAPI(
    title=f"{config.APP_NAME} — Multimodal AI Cloud API",
    description=(
        "Aplikasi Web Multimodal AI Multi-Provider dalam container Docker untuk Tugas Proyek Akhir "
        "Cloud Computing 2026. Mencakup Chatbot Streaming + PDF, Video Auto Subtitle, Model Arena, "
        "Audio-to-Text, Neural TTS, Translate, Vision OCR, Text-to-Image, dan Auto Caption."
    ),
    version=config.APP_VERSION,
    lifespan=lifespan,
)


@app.middleware("http")
async def cloud_security_middleware(request: Request, call_next):
    # Rate limit hanya untuk endpoint mutasi/inferensi AI
    if request.method == "POST" and request.url.path.startswith("/api/") and request.url.path != "/api/admin/verify":
        fwd = request.headers.get("x-forwarded-for", "")
        client_ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")
        allowed, retry_after = security.check_rate_limit(client_ip)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": f"Terlalu banyak permintaan. Coba lagi dalam {retry_after} detik."},
                headers={"Retry-After": str(retry_after)},
            )

    response = await call_next(request)
    response.headers["X-KanzAI-Instance"] = HOSTNAME
    return response


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ------------------------------- Schemas -------------------------------
class CreateSessionRequest(BaseModel):
    title: str = Field(default="Obrolan Baru", max_length=120)
    persona: str = Field(default="assistant")
    model: str = Field(default="")


class ChatRequest(BaseModel):
    session_id: str | None = None
    message: str = Field(..., min_length=1, max_length=12000)
    persona: str = Field(default="assistant")
    custom_system: str = Field(default="", max_length=2000)
    provider: str = Field(default="auto")
    model: str | None = None
    temperature: float = Field(default=0.6, ge=0.0, le=1.5)
    doc_name: str = Field(default="", max_length=200)
    doc_context: str = Field(default="", max_length=30000)


class ArenaRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=6000)
    providers: list[str] = Field(default_factory=lambda: ["groq", "gemini", "openrouter"])
    temperature: float = Field(default=0.5, ge=0.0, le=1.2)


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    voice: str = Field(default=config.TTS_DEFAULT_VOICE)
    rate: int = Field(default=0, ge=-40, le=40)
    pitch: int = Field(default=0, ge=-20, le=20)
    engine: str = Field(default="auto")


class TranslateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=8000)
    source_lang: str = Field(default="Auto-detect")
    target_lang: str = Field(default="English")
    tone: str = Field(default="Natural")
    provider: str = Field(default="auto")


class TextToImageRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=1500)
    negative_prompt: str = Field(default="", max_length=500)
    style: str = Field(default="realistic")
    aspect_ratio: str = Field(default="1:1")
    seed: int | None = None
    enhance_prompt: bool = True
    provider: str = Field(default="auto")
    prompt_provider: str = Field(default="auto")


class UpdateProviderRequest(BaseModel):
    api_key: str | None = None
    clear_key: bool = False
    base_url: str | None = None
    llm_model: str | None = None
    vision_model: str | None = None
    enabled: bool = True


# ------------------------------- Helpers -------------------------------
def _require_admin(x_admin_pin: str | None) -> None:
    if not security.verify_admin_pin(x_admin_pin):
        raise HTTPException(403, "PIN Admin diperlukan atau salah untuk mengubah pengaturan Provider API.")


def _find_sample_audio() -> Path | None:
    for p in SAMPLE_AUDIO_CANDIDATES:
        if p.exists():
            return p
    return None


def _save_uploaded_media(raw: bytes, ext: str, prefix: str = "up") -> str:
    fname = f"{prefix}_{uuid.uuid4().hex[:10]}{ext}"
    (config.MEDIA_DIR / fname).write_bytes(raw)
    return f"/media/{fname}"


def _build_chat_messages(history: list[dict], body: ChatRequest) -> list[dict]:
    persona_cfg = llm_service.PERSONA_PROMPTS.get(body.persona, llm_service.PERSONA_PROMPTS["assistant"])
    system_text = body.custom_system.strip() or persona_cfg["prompt"]
    messages: list[dict] = [{"role": "system", "content": system_text}]
    for item in history[-16:]:
        if item.get("role") in ("user", "assistant") and item.get("content"):
            messages.append({"role": item["role"], "content": item["content"]})

    user_content = body.message
    if body.doc_context.strip():
        label = body.doc_name.strip() or "Dokumen Lampiran"
        user_content = (
            f"[Dokumen Lampiran: {label}]\n"
            f"---\n{body.doc_context.strip()[:28000]}\n---\n\n"
            f"Pertanyaan pengguna:\n{body.message}"
        )
    messages.append({"role": "user", "content": user_content})
    return messages


def _extract_pdf_text_sync(raw: bytes) -> tuple[str, int]:
    reader = PdfReader(io.BytesIO(raw))
    pages = len(reader.pages)
    parts: list[str] = []
    for idx, page in enumerate(reader.pages[:60], 1):
        txt = (page.extract_text() or "").strip()
        if txt:
            parts.append(f"[Halaman {idx}]\n{txt}")
    return "\n\n".join(parts), pages


# ------------------------------- Core Routes -------------------------------
@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/media/{filename}", include_in_schema=False)
def serve_media(filename: str):
    safe_name = Path(filename).name
    target = config.MEDIA_DIR / safe_name
    if not target.exists() or not target.is_file():
        raise HTTPException(404, "File media tidak ditemukan.")
    return FileResponse(target)


@app.get("/health", tags=["System"])
def health():
    proc = psutil.Process(os.getpid())
    mem_mb = round(proc.memory_info().rss / (1024 * 1024), 1)
    providers = pm.list_providers_public()
    active_llm = [p["id"] for p in providers if "llm" in p["capabilities"] and p["configured"]]
    active_img = [p["id"] for p in providers if "image" in p["capabilities"] and p["configured"]]
    groq = pm.get_provider("groq")

    return {
        "app": "ok",
        "name": config.APP_NAME,
        "version": config.APP_VERSION,
        "author": config.APP_AUTHOR,
        "instance": HOSTNAME,
        "uptime_seconds": round(time.time() - APP_START_TIME, 1),
        "memory_mb": mem_mb,
        "auto_failover": config.AUTO_FAILOVER,
        "admin_pin_protected": security.is_admin_pin_enabled(),
        "rate_limit_per_min": config.RATE_LIMIT_PER_MIN,
        "active_llm_providers": active_llm,
        "active_image_providers": active_img,
        "skills_enabled": [
            "chatbot_llm_streaming",
            "chat_pdf_document",
            "model_arena",
            "audio_to_text",
            "text_to_audio",
            "translate_multi_language",
            "image_to_text",
            "text_to_image",
            "video_auto_subtitle",
            "auto_caption_social",
        ],
        "stt": {"provider": "groq", "model": config.STT_MODEL, "api_key_terisi": bool(groq["api_key"])},
        "llm": {
            "provider": active_llm[0] if active_llm else "none",
            "model": pm.get_provider(active_llm[0])["llm_model"] if active_llm else config.LLM_MODEL,
            "api_key_terisi": bool(active_llm),
        },
        "vision": {
            "provider": active_llm[0] if active_llm else "none",
            "model": pm.get_provider(active_llm[0])["vision_model"] if active_llm else config.VISION_MODEL,
            "api_key_terisi": bool(active_llm),
        },
        "tts": {"provider": f"{config.TTS_PROVIDER} (+gTTS)", "default_voice": config.TTS_DEFAULT_VOICE},
        "image_gen": {"providers": active_img},
    }


@app.get("/api/config", tags=["System"])
async def get_app_config():
    providers = pm.list_providers_public()
    active_llm = [p["id"] for p in providers if "llm" in p["capabilities"] and p["configured"]]
    default_pid = active_llm[0] if active_llm else "groq"
    models = await llm_service.list_available_models(default_pid)

    return {
        "app_name": config.APP_NAME,
        "version": config.APP_VERSION,
        "author": config.APP_AUTHOR,
        "instance": HOSTNAME,
        "auto_failover": config.AUTO_FAILOVER,
        "admin_pin_required": security.is_admin_pin_enabled(),
        "default_provider": default_pid,
        "default_llm_model": pm.get_provider(default_pid)["llm_model"],
        "default_vision_model": pm.get_provider(default_pid)["vision_model"],
        "default_stt_model": config.STT_MODEL,
        "available_models": models,
        "providers": providers,
        "personas": [{"id": k, "label": v["label"]} for k, v in llm_service.PERSONA_PROMPTS.items()],
        "voices": audio_service.AVAILABLE_VOICES,
        "languages": SUPPORTED_LANGUAGES,
        "image_styles": [
            {"id": "realistic", "label": "Fotorealistik"},
            {"id": "digital_art", "label": "Digital Art"},
            {"id": "anime", "label": "Anime / Ghibli"},
            {"id": "3d_isometric", "label": "3D Isometric"},
            {"id": "cyberpunk", "label": "Cyberpunk Neon"},
            {"id": "watercolor", "label": "Cat Air (Watercolor)"},
            {"id": "pixel_art", "label": "Retro Pixel Art"},
            {"id": "minimalist", "label": "Poster Minimalis"},
        ],
        "aspect_ratios": list(image_service.ASPECT_RATIOS.keys()),
        "has_sample_audio": _find_sample_audio() is not None,
        "api_key_ready": bool(active_llm),
    }


@app.post("/api/admin/verify", tags=["Security"])
def verify_admin(x_admin_pin: str | None = Header(default=None)):
    ok = security.verify_admin_pin(x_admin_pin)
    if not ok:
        raise HTTPException(403, "PIN Admin salah.")
    return {"ok": True, "admin_pin_required": security.is_admin_pin_enabled()}


# ------------------------------- Multi-Provider Management -------------------------------
@app.get("/api/providers", tags=["Multi-Provider"])
def list_providers():
    return {
        "auto_failover": config.AUTO_FAILOVER,
        "admin_pin_required": security.is_admin_pin_enabled(),
        "providers": pm.list_providers_public(),
    }


@app.put("/api/providers/{provider_id}", tags=["Multi-Provider"])
def update_provider(
    provider_id: str,
    body: UpdateProviderRequest,
    x_admin_pin: str | None = Header(default=None),
):
    _require_admin(x_admin_pin)
    pid = provider_id.lower().strip()
    if pid not in pm.PROVIDER_CATALOG:
        raise HTTPException(404, f"Provider '{provider_id}' tidak ditemukan.")

    key_val: str | None = "" if body.clear_key else (body.api_key if (body.api_key and body.api_key.strip()) else None)
    db.save_provider_override(
        pid,
        api_key=key_val,
        base_url=body.base_url,
        llm_model=body.llm_model,
        vision_model=body.vision_model,
        enabled=body.enabled,
    )
    llm_service.clear_model_cache(pid)
    safe = {k: v for k, v in pm.get_provider(pid).items() if k != "api_key"}
    return {"saved": True, "provider": safe}


@app.delete("/api/providers/{provider_id}", tags=["Multi-Provider"])
def reset_provider(provider_id: str, x_admin_pin: str | None = Header(default=None)):
    _require_admin(x_admin_pin)
    pid = provider_id.lower().strip()
    if pid not in pm.PROVIDER_CATALOG:
        raise HTTPException(404, f"Provider '{provider_id}' tidak ditemukan.")
    db.delete_provider_override(pid)
    llm_service.clear_model_cache(pid)
    safe = {k: v for k, v in pm.get_provider(pid).items() if k != "api_key"}
    return {"reset": True, "provider": safe}


@app.post("/api/providers/{provider_id}/test", tags=["Multi-Provider"])
async def test_provider_endpoint(provider_id: str, x_admin_pin: str | None = Header(default=None)):
    _require_admin(x_admin_pin)
    pid = provider_id.lower().strip()
    if pid not in pm.PROVIDER_CATALOG:
        raise HTTPException(404, f"Provider '{provider_id}' tidak ditemukan.")
    return await pm.test_provider(pid)


@app.get("/api/providers/{provider_id}/models", tags=["Multi-Provider"])
async def get_provider_models(provider_id: str, refresh: bool = Query(default=False)):
    pid = provider_id.lower().strip()
    if pid != "auto" and pid not in pm.PROVIDER_CATALOG:
        raise HTTPException(404, f"Provider '{provider_id}' tidak ditemukan.")
    models = await llm_service.list_available_models(pid, force=refresh)
    return {"provider": pid, "models": models}


# ------------------------------- [1] Chatbot LLM (Streaming + PDF) -------------------------------
@app.get("/api/chat/sessions", tags=["1. Chatbot LLM"])
def list_sessions():
    return {"sessions": db.list_chat_sessions()}


@app.post("/api/chat/sessions", tags=["1. Chatbot LLM"])
def create_session(body: CreateSessionRequest):
    return db.create_chat_session(title=body.title, persona=body.persona, model=body.model or config.LLM_MODEL)


@app.get("/api/chat/sessions/{session_id}", tags=["1. Chatbot LLM"])
def get_session(session_id: str):
    sess = db.get_chat_session(session_id)
    if not sess:
        raise HTTPException(404, "Sesi obrolan tidak ditemukan.")
    return sess


@app.delete("/api/chat/sessions/{session_id}", tags=["1. Chatbot LLM"])
def remove_session(session_id: str):
    if not db.delete_chat_session(session_id):
        raise HTTPException(404, "Sesi obrolan tidak ditemukan.")
    return {"deleted": True, "session_id": session_id}


@app.post("/api/chat/extract-doc", tags=["1. Chatbot LLM"])
async def extract_document(file: UploadFile = File(...)):
    name = file.filename or "dokumen.txt"
    ext = Path(name).suffix.lower()
    if ext not in config.ALLOWED_DOC_EXT:
        raise HTTPException(
            400, f"Format {ext} belum didukung. Gunakan: {', '.join(sorted(config.ALLOWED_DOC_EXT))}"
        )
    raw = await file.read()
    if len(raw) > config.MAX_DOC_MB * 1024 * 1024:
        raise HTTPException(413, f"Ukuran dokumen melebihi {config.MAX_DOC_MB} MB.")

    page_count = 1
    if ext == ".pdf":
        try:
            text, page_count = await run_in_threadpool(_extract_pdf_text_sync, raw)
        except Exception as exc:
            raise HTTPException(400, f"Gagal membaca PDF: {exc}") from exc
    else:
        text = raw.decode("utf-8", errors="ignore").strip()

    if not text.strip():
        raise HTTPException(422, "Dokumen tidak memiliki teks yang dapat dibaca (PDF scan gambar gunakan Image to Text OCR).")

    truncated = len(text) > 28000
    clipped = text[:28000]
    return {
        "filename": name,
        "page_count": page_count,
        "char_count": len(clipped),
        "truncated": truncated,
        "text": clipped,
        "preview": clipped[:240],
    }


@app.post("/api/chat", tags=["1. Chatbot LLM"])
async def send_chat(body: ChatRequest):
    t0 = time.time()
    session_id = body.session_id
    is_new_session = False
    if not session_id:
        title = body.message.strip().splitlines()[0][:55] or "Obrolan Baru"
        sess = db.create_chat_session(title=title, persona=body.persona, model=body.model or config.LLM_MODEL)
        session_id = sess["id"]
        history = []
        is_new_session = True
    else:
        sess = db.get_chat_session(session_id)
        if not sess:
            raise HTTPException(404, "Sesi obrolan tidak ditemukan.")
        history = sess["messages"]
        if len(history) == 0:
            is_new_session = True

    stored_user = f"[Lampiran: {body.doc_name}]\n{body.message}" if body.doc_name else body.message
    auto_title = (body.message.strip().splitlines()[0][:55] or "Obrolan Baru") if is_new_session else None
    db.append_chat_message(session_id, "user", stored_user, new_title=auto_title)
    messages = _build_chat_messages(history, body)

    try:
        reply_text, used_model, used_provider = await llm_service.call_openai_chat(
            messages,
            capability="llm",
            provider=body.provider,
            model=body.model,
            temperature=body.temperature,
        )
    except Exception as exc:
        db.log_activity("chatbot", "Chat Error", body.message[:200], str(exc), status="error")
        raise HTTPException(502, str(exc)) from exc

    latency_ms = int((time.time() - t0) * 1000)
    saved_msg = db.append_chat_message(
        session_id, "assistant", reply_text, latency_ms=latency_ms, model=f"{used_provider}/{used_model}"
    )
    db.log_activity(
        skill="chatbot",
        title=auto_title or sess.get("title", "Chatbot LLM"),
        input_preview=stored_user,
        output_preview=reply_text,
        meta={"persona": body.persona, "provider": used_provider, "model": used_model, "session_id": session_id},
        latency_ms=latency_ms,
    )
    return {
        "session_id": session_id,
        "message": saved_msg,
        "reply": reply_text,
        "provider": used_provider,
        "model": used_model,
        "latency_ms": latency_ms,
    }


@app.post("/api/chat/stream", tags=["1. Chatbot LLM"])
async def send_chat_stream(body: ChatRequest):
    t0 = time.time()
    session_id = body.session_id
    is_new_session = False
    if not session_id:
        title = body.message.strip().splitlines()[0][:55] or "Obrolan Baru"
        sess = db.create_chat_session(title=title, persona=body.persona, model=body.model or config.LLM_MODEL)
        session_id = sess["id"]
        history = []
        is_new_session = True
    else:
        sess = db.get_chat_session(session_id)
        if not sess:
            raise HTTPException(404, "Sesi obrolan tidak ditemukan.")
        history = sess["messages"]
        if len(history) == 0:
            is_new_session = True

    stored_user = f"[Lampiran: {body.doc_name}]\n{body.message}" if body.doc_name else body.message
    auto_title = (body.message.strip().splitlines()[0][:55] or "Obrolan Baru") if is_new_session else None
    db.append_chat_message(session_id, "user", stored_user, new_title=auto_title)
    messages = _build_chat_messages(history, body)

    async def event_gen():
        yield f"data: {json.dumps({'type': 'session', 'session_id': session_id})}\n\n"
        async for ev in llm_service.stream_openai_chat(
            messages,
            provider=body.provider,
            model=body.model,
            temperature=body.temperature,
        ):
            if ev["type"] == "done":
                latency_ms = int((time.time() - t0) * 1000)
                full_text = ev["full_text"]
                used_provider = ev["provider"]
                used_model = ev["model"]
                db.append_chat_message(
                    session_id, "assistant", full_text, latency_ms=latency_ms, model=f"{used_provider}/{used_model}"
                )
                db.log_activity(
                    skill="chatbot",
                    title=auto_title or sess.get("title", "Chatbot LLM"),
                    input_preview=stored_user,
                    output_preview=full_text,
                    meta={
                        "persona": body.persona,
                        "provider": used_provider,
                        "model": used_model,
                        "session_id": session_id,
                        "stream": True,
                    },
                    latency_ms=latency_ms,
                )
                yield f"data: {json.dumps({'type': 'done', 'session_id': session_id, 'provider': used_provider, 'model': used_model, 'latency_ms': latency_ms})}\n\n"
            elif ev["type"] == "error":
                db.log_activity("chatbot", "Chat Stream Error", body.message[:200], ev["detail"], status="error")
                yield f"data: {json.dumps(ev)}\n\n"
            else:
                yield f"data: {json.dumps(ev)}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ------------------------------- [Bonus] Model Arena -------------------------------
async def _run_arena_one(pid: str, prompt: str, temperature: float) -> dict:
    t0 = time.time()
    try:
        prov = pm.get_provider(pid)
        if not prov["configured"]:
            return {
                "provider": pid,
                "provider_name": prov["name"],
                "model": prov["llm_model"],
                "ok": False,
                "reply": "",
                "error": "Provider belum diatur / tidak aktif.",
                "latency_ms": 0,
                "chars_per_sec": 0,
            }
        headers = {"Authorization": f"Bearer {prov['api_key'] or 'ollama'}", **prov["extra_headers"]}
        model_id = prov["llm_model"]
        payload = {
            "model": model_id,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": "Jawab dengan jelas, akurat, dan ringkas dalam Bahasa Indonesia."},
                {"role": "user", "content": prompt},
            ],
        }
        import httpx, re
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(f"{prov['base_url']}/chat/completions", headers=headers, json=payload)
        latency_ms = int((time.time() - t0) * 1000)
        if resp.status_code != 200:
            return {
                "provider": pid,
                "provider_name": prov["name"],
                "model": model_id,
                "ok": False,
                "reply": "",
                "error": f"HTTP {resp.status_code}: {resp.text[:180]}",
                "latency_ms": latency_ms,
                "chars_per_sec": 0,
            }
        content = resp.json()["choices"][0]["message"].get("content", "")
        cleaned = re.sub(r"<think>.*?</think>\s*", "", str(content), flags=re.DOTALL).strip()
        cps = round(len(cleaned) / max(latency_ms / 1000.0, 0.05), 1)
        return {
            "provider": pid,
            "provider_name": prov["name"],
            "model": model_id,
            "ok": True,
            "reply": cleaned,
            "error": "",
            "latency_ms": latency_ms,
            "chars_per_sec": cps,
        }
    except Exception as exc:
        return {
            "provider": pid,
            "provider_name": pid,
            "model": "",
            "ok": False,
            "reply": "",
            "error": str(exc),
            "latency_ms": int((time.time() - t0) * 1000),
            "chars_per_sec": 0,
        }


@app.post("/api/arena", tags=["Arena Model"])
async def run_model_arena(body: ArenaRequest):
    selected = []
    for p in body.providers:
        pid = p.lower().strip()
        if pid in pm.PROVIDER_CATALOG and "llm" in pm.PROVIDER_CATALOG[pid]["capabilities"] and pid not in selected:
            selected.append(pid)
    if not selected:
        selected = [p["id"] for p in pm.list_providers_public() if "llm" in p["capabilities"] and p["configured"]]
    if not selected:
        raise HTTPException(400, "Tidak ada provider LLM aktif untuk dibandingkan.")

    t0 = time.time()
    results = await asyncio.gather(*[_run_arena_one(pid, body.prompt, body.temperature) for pid in selected])
    total_ms = int((time.time() - t0) * 1000)

    ok_runs = [r for r in results if r["ok"]]
    fastest = min(ok_runs, key=lambda x: x["latency_ms"])["provider"] if ok_runs else None

    summary = ", ".join(
        f"{r['provider']}={round(r['latency_ms']/1000, 2)}s" if r["ok"] else f"{r['provider']}=err"
        for r in results
    )
    db.log_activity(
        skill="arena",
        title=body.prompt[:80],
        input_preview=f"Bandingkan: {', '.join(selected)}",
        output_preview=summary,
        meta={"providers": selected, "fastest": fastest},
        latency_ms=total_ms,
    )
    return {
        "prompt": body.prompt,
        "results": results,
        "fastest_provider": fastest,
        "total_latency_ms": total_ms,
    }


# ------------------------------- [2] Audio to Text -------------------------------
async def _run_audio_pipeline(
    audio_path: str, judul: str, bahasa: str, ringkas: bool, source_name: str, provider: str = "auto"
):
    t0 = time.time()
    try:
        stt_res = await audio_service.transcribe_audio(audio_path, bahasa)
    except Exception as exc:
        db.log_activity("audio_to_text", judul or source_name, source_name, str(exc), status="error")
        raise HTTPException(502, str(exc)) from exc
    t_stt = time.time() - t0

    if not stt_res["teks_polos"]:
        raise HTTPException(422, "Tidak ada suara yang berhasil dikenali dari audio.")

    notulen, t_llm, llm_model, llm_provider = "", 0.0, "", ""
    if ringkas and config.LLM_PROVIDER != "none":
        t1 = time.time()
        try:
            notulen, llm_model, llm_provider = await llm_service.generate_meeting_minutes(
                stt_res["teks_polos"], judul or source_name, provider=provider
            )
        except Exception as exc:
            notulen = f"(Gagal membuat notulen otomatis: {exc})"
        t_llm = time.time() - t1

    total_ms = int((time.time() - t0) * 1000)
    db.log_activity(
        skill="audio_to_text",
        title=judul or source_name,
        input_preview=f"File: {source_name} · Durasi: {stt_res['durasi_audio']} · Bahasa: {stt_res['bahasa_terdeteksi']}",
        output_preview=notulen or stt_res["teks_polos"],
        meta={
            "stt_model": stt_res["model"],
            "llm_provider": llm_provider,
            "llm_model": llm_model,
            "durasi": stt_res["durasi_audio"],
            "bahasa": stt_res["bahasa_terdeteksi"],
        },
        latency_ms=total_ms,
    )
    return {
        "judul": judul or source_name,
        "bahasa_terdeteksi": stt_res["bahasa_terdeteksi"],
        "durasi_audio": stt_res["durasi_audio"],
        "jumlah_segmen": stt_res["jumlah_segmen"],
        "waktu_transkrip_detik": round(t_stt, 2),
        "waktu_ringkasan_detik": round(t_llm, 2),
        "stt_model": stt_res["model"],
        "llm_provider": llm_provider,
        "llm_model": llm_model,
        "transkrip": stt_res["transkrip"],
        "teks_polos": stt_res["teks_polos"],
        "srt": stt_res["srt"],
        "notulen": notulen,
    }


@app.post("/api/audio-to-text", tags=["2. Audio to Text"])
@app.post("/api/notulen", tags=["2. Audio to Text"])
async def audio_to_text(
    file: UploadFile = File(...),
    judul: str = Form(""),
    bahasa: str = Form("id"),
    ringkas: bool = Form(True),
    provider: str = Form("auto"),
):
    ext = Path(file.filename or "audio.webm").suffix.lower() or ".webm"
    if ext not in config.ALLOWED_AUDIO_EXT:
        raise HTTPException(
            400, f"Format {ext} tidak didukung. Gunakan: {', '.join(sorted(config.ALLOWED_AUDIO_EXT))}"
        )

    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    try:
        if os.path.getsize(tmp_path) > config.MAX_AUDIO_MB * 1024 * 1024:
            raise HTTPException(413, f"Ukuran file melebihi batas {config.MAX_AUDIO_MB} MB.")
        return await _run_audio_pipeline(tmp_path, judul, bahasa, ringkas, file.filename or "rekaman", provider=provider)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.post("/api/audio-to-text/sample", tags=["2. Audio to Text"])
async def audio_to_text_sample(ringkas: bool = Form(True), provider: str = Form("auto")):
    sample = _find_sample_audio()
    if not sample:
        raise HTTPException(404, "File audio contoh tidak ditemukan di server.")
    return await _run_audio_pipeline(
        str(sample),
        judul="Rapat Koordinasi Unit TIK (Audio Contoh)",
        bahasa="en",
        ringkas=ringkas,
        source_name=sample.name,
        provider=provider,
    )


# ------------------------------- [3] Text to Audio -------------------------------
@app.post("/api/text-to-audio", tags=["3. Text to Audio"])
async def text_to_audio(body: TTSRequest):
    t0 = time.time()
    try:
        res = await audio_service.synthesize_speech(
            text=body.text, voice=body.voice, rate=body.rate, pitch=body.pitch, engine=body.engine
        )
    except Exception as exc:
        db.log_activity("text_to_audio", "TTS Error", body.text[:200], str(exc), status="error")
        raise HTTPException(502, f"Gagal membuat audio: {exc}") from exc

    latency_ms = int((time.time() - t0) * 1000)
    db.log_activity(
        skill="text_to_audio",
        title=f"TTS · {res['voice']}",
        input_preview=body.text,
        output_preview=f"Audio MP3 ({res['size_kb']} KB) via {res['engine']}",
        media_url=res["audio_url"],
        meta={"voice": res["voice"], "engine": res["engine"], "rate": body.rate, "pitch": body.pitch},
        latency_ms=latency_ms,
    )
    return {**res, "latency_ms": latency_ms}


# ------------------------------- [4] Translate -------------------------------
@app.post("/api/translate", tags=["4. Translate Multi Language"])
async def translate(body: TranslateRequest):
    t0 = time.time()
    try:
        res, used_model, used_provider = await llm_service.translate_text(
            text=body.text,
            source_lang=body.source_lang,
            target_lang=body.target_lang,
            tone=body.tone,
            provider=body.provider,
        )
    except Exception as exc:
        db.log_activity("translate", "Translate Error", body.text[:200], str(exc), status="error")
        raise HTTPException(502, str(exc)) from exc

    latency_ms = int((time.time() - t0) * 1000)
    db.log_activity(
        skill="translate",
        title=f"{res['detected_language']} → {body.target_lang}",
        input_preview=body.text,
        output_preview=res["translated_text"],
        meta={
            "source": res["detected_language"],
            "target": body.target_lang,
            "tone": body.tone,
            "provider": used_provider,
            "model": used_model,
        },
        latency_ms=latency_ms,
    )
    return {
        **res,
        "target_lang": body.target_lang,
        "tone": body.tone,
        "provider": used_provider,
        "model": used_model,
        "latency_ms": latency_ms,
    }


# ------------------------------- [5] Image to Text -------------------------------
@app.post("/api/image-to-text", tags=["5. Image to Text"])
async def image_to_text(
    file: UploadFile = File(...),
    mode: str = Form("describe"),
    question: str = Form(""),
    language: str = Form("Bahasa Indonesia"),
    provider: str = Form("auto"),
):
    ext = Path(file.filename or "image.jpg").suffix.lower()
    if ext not in config.ALLOWED_IMAGE_EXT:
        raise HTTPException(
            400, f"Format gambar {ext} tidak didukung. Gunakan: {', '.join(sorted(config.ALLOWED_IMAGE_EXT))}"
        )

    raw = await file.read()
    if len(raw) > config.MAX_IMAGE_MB * 1024 * 1024:
        raise HTTPException(413, f"Ukuran gambar melebihi batas {config.MAX_IMAGE_MB} MB.")

    t0 = time.time()
    try:
        data_uri, width, height = await run_in_threadpool(image_service.prepare_image_base64, raw)
    except Exception as exc:
        raise HTTPException(400, f"File bukan gambar yang valid: {exc}") from exc

    media_url = _save_uploaded_media(raw, ext, prefix="vis")
    try:
        result_text, used_model, used_provider = await llm_service.analyze_image(
            data_uri=data_uri, mode=mode, question=question, language=language, provider=provider
        )
    except Exception as exc:
        db.log_activity("image_to_text", f"Vision Error ({mode})", file.filename or "", str(exc), status="error")
        raise HTTPException(502, str(exc)) from exc

    latency_ms = int((time.time() - t0) * 1000)
    db.log_activity(
        skill="image_to_text",
        title=f"Vision ({mode.upper()}) · {file.filename or 'gambar'}",
        input_preview=question or f"Mode: {mode} · Resolusi: {width}x{height}",
        output_preview=result_text,
        media_url=media_url,
        meta={"mode": mode, "provider": used_provider, "model": used_model, "width": width, "height": height},
        latency_ms=latency_ms,
    )
    return {
        "result": result_text,
        "mode": mode,
        "width": width,
        "height": height,
        "image_url": media_url,
        "provider": used_provider,
        "model": used_model,
        "latency_ms": latency_ms,
    }


# ------------------------------- [6] Text to Image -------------------------------
@app.post("/api/text-to-image", tags=["6. Text to Image"])
async def text_to_image(body: TextToImageRequest):
    t0 = time.time()
    final_prompt = body.prompt.strip()
    if body.enhance_prompt:
        final_prompt = await llm_service.enhance_image_prompt(
            body.prompt,
            style=body.style,
            negative_prompt=body.negative_prompt,
            provider=body.prompt_provider,
        )
    else:
        suffix = llm_service.STYLE_SUFFIXES.get(body.style, "")
        if suffix:
            final_prompt = f"{final_prompt}, {suffix}"

    try:
        res = await image_service.generate_image(
            final_prompt=final_prompt, aspect_ratio=body.aspect_ratio, seed=body.seed, provider=body.provider
        )
    except Exception as exc:
        db.log_activity("text_to_image", "Image Gen Error", body.prompt[:200], str(exc), status="error")
        raise HTTPException(502, str(exc)) from exc

    latency_ms = int((time.time() - t0) * 1000)
    db.log_activity(
        skill="text_to_image",
        title=body.prompt[:80],
        input_preview=final_prompt,
        output_preview=f"{res['width']}x{res['height']} ({res['size_kb']} KB) · {res['provider']}",
        media_url=res["image_url"],
        meta={"style": body.style, "aspect_ratio": body.aspect_ratio, "seed": res["seed"], "provider": res["provider"]},
        latency_ms=latency_ms,
    )
    return {
        **res,
        "original_prompt": body.prompt,
        "enhanced_prompt": final_prompt,
        "style": body.style,
        "aspect_ratio": body.aspect_ratio,
        "latency_ms": latency_ms,
    }


# ------------------------------- [7A] Video Auto Subtitle -------------------------------
@app.post("/api/video-subtitle", tags=["7. Auto Caption & Subtitle"])
async def video_auto_subtitle(
    file: UploadFile = File(...),
    bahasa: str = Form(""),
    translate_to: str = Form("none"),
    burn_in: bool = Form(False),
    provider: str = Form("auto"),
):
    orig_name = file.filename or "video.mp4"
    ext = Path(orig_name).suffix.lower()
    if ext not in config.ALLOWED_VIDEO_EXT:
        raise HTTPException(
            400, f"Format video {ext} tidak didukung. Gunakan: {', '.join(sorted(config.ALLOWED_VIDEO_EXT))}"
        )

    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    t0 = time.time()
    try:
        size_mb = os.path.getsize(tmp_path) / (1024 * 1024)
        if size_mb > config.MAX_VIDEO_MB:
            raise HTTPException(413, f"Ukuran video melebihi batas {config.MAX_VIDEO_MB} MB.")

        stt_res = await audio_service.transcribe_audio(tmp_path, bahasa)
        segmen = stt_res["segmen"]
        if not stt_res["teks_polos"]:
            raise HTTPException(422, "Tidak ada suara yang berhasil dikenali pada video.")

        tr_model, tr_provider = "", ""
        if translate_to and translate_to.lower() != "none":
            segmen, tr_model, tr_provider = await video_service.translate_segments(
                segmen, target_lang=translate_to, provider=provider
            )

        transkrip_ts, _, srt_text = audio_service.format_segments(segmen)
        vtt_text = video_service.segments_to_vtt(segmen)

        uid = uuid.uuid4().hex[:10]
        srt_name = f"sub_{uid}.srt"
        vtt_name = f"sub_{uid}.vtt"
        (config.MEDIA_DIR / srt_name).write_text(srt_text, encoding="utf-8")
        (config.MEDIA_DIR / vtt_name).write_text(vtt_text, encoding="utf-8")

        preview_name = await run_in_threadpool(video_service.save_preview_video_sync, tmp_path, ext)
        burned_url = ""
        if burn_in:
            burned_name = f"subbed_{uid}.mp4"
            burned_path = config.MEDIA_DIR / burned_name
            await run_in_threadpool(video_service.burn_subtitles_sync, tmp_path, srt_text, str(burned_path))
            burned_url = f"/media/{burned_name}"

        latency_ms = int((time.time() - t0) * 1000)
        db.log_activity(
            skill="auto_caption",
            title=f"Subtitle Video · {orig_name}",
            input_preview=f"Durasi: {stt_res['durasi_audio']} · Burn-in: {'Ya' if burn_in else 'Tidak'} · Terjemah: {translate_to}",
            output_preview=transkrip_ts[:800],
            meta={
                "type": "video_subtitle",
                "durasi": stt_res["durasi_audio"],
                "bahasa": stt_res["bahasa_terdeteksi"],
                "translate_to": translate_to,
                "burn_in": burn_in,
            },
            latency_ms=latency_ms,
        )
        return {
            "filename": orig_name,
            "bahasa_terdeteksi": stt_res["bahasa_terdeteksi"],
            "durasi_audio": stt_res["durasi_audio"],
            "jumlah_segmen": len(segmen),
            "translated_to": translate_to if translate_to.lower() != "none" else "",
            "translate_provider": tr_provider,
            "translate_model": tr_model,
            "video_url": f"/media/{preview_name}",
            "burned_url": burned_url,
            "srt_url": f"/media/{srt_name}",
            "vtt_url": f"/media/{vtt_name}",
            "srt": srt_text,
            "transkrip": transkrip_ts,
            "latency_ms": latency_ms,
        }
    except HTTPException:
        raise
    except Exception as exc:
        db.log_activity("auto_caption", f"Video Subtitle Error", orig_name, str(exc), status="error")
        raise HTTPException(502, f"Gagal membuat subtitle video: {exc}") from exc
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


# ------------------------------- [7B] Auto Caption Sosmed -------------------------------
@app.post("/api/auto-caption", tags=["7. Auto Caption & Subtitle"])
async def auto_caption(
    file: UploadFile | None = File(default=None),
    context_text: str = Form(""),
    platform_name: str = Form("Instagram"),
    tone: str = Form("Menarik & Engaging"),
    language: str = Form("Bahasa Indonesia"),
    provider: str = Form("auto"),
):
    if file is None and not context_text.strip():
        raise HTTPException(400, "Unggah foto atau isi konteks topik terlebih dahulu.")

    t0 = time.time()
    data_uri = None
    media_url = ""

    if file is not None and file.filename:
        ext = Path(file.filename).suffix.lower()
        if ext not in config.ALLOWED_IMAGE_EXT:
            raise HTTPException(400, f"Format gambar {ext} tidak didukung.")
        raw = await file.read()
        if len(raw) > config.MAX_IMAGE_MB * 1024 * 1024:
            raise HTTPException(413, f"Ukuran gambar melebihi batas {config.MAX_IMAGE_MB} MB.")
        try:
            data_uri, _, _ = await run_in_threadpool(image_service.prepare_image_base64, raw)
        except Exception as exc:
            raise HTTPException(400, f"File gambar tidak valid: {exc}") from exc
        media_url = _save_uploaded_media(raw, ext, prefix="cap")

    try:
        res, used_model, used_provider = await llm_service.generate_auto_caption(
            data_uri=data_uri,
            context_text=context_text,
            platform=platform_name,
            tone=tone,
            language=language,
            provider=provider,
        )
    except Exception as exc:
        db.log_activity("auto_caption", f"Caption Error ({platform_name})", context_text[:200], str(exc), status="error")
        raise HTTPException(502, str(exc)) from exc

    latency_ms = int((time.time() - t0) * 1000)
    first_cap = res["captions"][0]["text"] if res.get("captions") else res.get("visual_summary", "")
    db.log_activity(
        skill="auto_caption",
        title=f"Caption {platform_name} · {tone}",
        input_preview=context_text or (file.filename if file else "Foto"),
        output_preview=first_cap,
        media_url=media_url,
        meta={"platform": platform_name, "tone": tone, "language": language, "provider": used_provider, "model": used_model},
        latency_ms=latency_ms,
    )
    return {
        **res,
        "platform": platform_name,
        "tone": tone,
        "image_url": media_url,
        "provider": used_provider,
        "model": used_model,
        "latency_ms": latency_ms,
    }


# ------------------------------- History & Telemetry -------------------------------
@app.get("/api/history", tags=["Cloud & History"])
def get_history(skill: str = Query(default="all"), limit: int = Query(default=40, ge=1, le=200)):
    return {"items": db.list_activities(skill=skill, limit=limit)}


@app.delete("/api/history/{log_id}", tags=["Cloud & History"])
def remove_history(log_id: str):
    if not db.delete_activity(log_id):
        raise HTTPException(404, "Riwayat tidak ditemukan.")
    return {"deleted": True, "id": log_id}


@app.get("/api/telemetry", tags=["Cloud & History"])
def get_telemetry():
    proc = psutil.Process(os.getpid())
    vm = psutil.virtual_memory()
    disk = shutil.disk_usage(str(config.DATA_DIR))
    media_files = list(config.MEDIA_DIR.glob("*")) if config.MEDIA_DIR.exists() else []
    media_kb = round(sum(f.stat().st_size for f in media_files if f.is_file()) / 1024, 1)

    return {
        "system": {
            "hostname": HOSTNAME,
            "python_version": platform.python_version(),
            "os": f"{platform.system()} {platform.release()}",
            "uptime_seconds": round(time.time() - APP_START_TIME, 1),
            "process_memory_mb": round(proc.memory_info().rss / (1024 * 1024), 1),
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "host_ram_percent": vm.percent,
            "storage_free_gb": round(disk.free / (1024**3), 2),
            "media_files_count": len(media_files),
            "media_storage_kb": media_kb,
        },
        "usage": db.get_telemetry_summary(),
        "providers": pm.list_providers_public(),
        "health": health(),
    }
