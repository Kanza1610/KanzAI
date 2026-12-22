"""
Konfigurasi terpusat KanzAI (dibaca dari environment variables / .env).
Mendukung arsitektur Multi-Provider Cloud API + Auto-Failover:
  - Groq (LLM, Vision, Whisper STT — default gratis)
  - Google Gemini (LLM & Vision — gratis via AI Studio)
  - OpenRouter (puluhan model gratis berlabel :free)
  - Ollama (Lokal / Server Lab Kampus tanpa API key)
  - Hugging Face Inference (Text-to-Image FLUX.1-schnell gratis)
  - Pollinations.ai (Text-to-Image gratis tanpa API key)
  - Edge Neural TTS & gTTS (Text-to-Audio gratis tanpa API key)
"""
import os
from pathlib import Path

APP_NAME = os.getenv("APP_NAME", "KanzAI")
APP_VERSION = "1.2.0"
APP_AUTHOR = os.getenv("APP_AUTHOR", "Elbha Aulia Kanza Prathista (23670114)")

# Keamanan & Cloud Deploy
ADMIN_PIN = os.getenv("ADMIN_PIN", "").strip()
SECRET_KEY = os.getenv("KANZAI_SECRET_KEY", "").strip()
RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "35"))

# Direktori data persisten (SQLite + media hasil AI)
DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
if not DATA_DIR.exists():
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        DATA_DIR = Path(__file__).resolve().parent.parent / "data"
        DATA_DIR.mkdir(parents=True, exist_ok=True)

MEDIA_DIR = DATA_DIR / "media"
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "kanzai.db"

# ---------------- Multi-Provider Defaults ----------------
DEFAULT_LLM_PROVIDER = os.getenv("DEFAULT_LLM_PROVIDER", "groq").lower()
AUTO_FAILOVER = os.getenv("AUTO_FAILOVER", "true").lower() in ("1", "true", "yes", "on")

# [1] Groq (compat dengan variabel .env lama STT_API_KEY / LLM_API_KEY)
STT_PROVIDER = os.getenv("STT_PROVIDER", "api").lower()
STT_BASE_URL = os.getenv("STT_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
STT_API_KEY = os.getenv("STT_API_KEY", "").strip()
STT_MODEL = os.getenv("STT_MODEL", "whisper-large-v3-turbo").strip()
STT_MAX_MB = float(os.getenv("STT_MAX_MB", "24"))

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "api").lower()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip() or STT_API_KEY
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip() or LLM_API_KEY or STT_API_KEY
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
GROQ_LLM_MODEL = os.getenv("GROQ_LLM_MODEL", LLM_MODEL).strip()
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", os.getenv("VISION_MODEL", "qwen/qwen3.8-27b")).strip()

# [2] Google Gemini (OpenAI-compatible endpoint)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_BASE_URL = os.getenv(
    "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai"
).rstrip("/")
GEMINI_LLM_MODEL = os.getenv("GEMINI_LLM_MODEL", "gemini-3.5-flash-lite").strip()
GEMINI_VISION_MODEL = os.getenv("GEMINI_VISION_MODEL", "gemini-3.5-flash-lite").strip()

# [3] OpenRouter (puluhan model gratis :free)
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
OPENROUTER_LLM_MODEL = os.getenv("OPENROUTER_LLM_MODEL", "openrouter/free").strip()
OPENROUTER_VISION_MODEL = os.getenv("OPENROUTER_VISION_MODEL", "google/gemma-3-27b-it:free").strip()

# [4] Ollama (Lokal / Server Kampus)
OLLAMA_ENABLED = os.getenv("OLLAMA_ENABLED", "false").lower() in ("1", "true", "yes", "on")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434/v1").rstrip("/")
OLLAMA_LLM_MODEL = os.getenv("OLLAMA_LLM_MODEL", "qwen2.5:3b").strip()
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL", "llava").strip()

# Fallback model internal per provider
LLM_FALLBACK_MODELS = [
    m.strip()
    for m in os.getenv("LLM_FALLBACK_MODELS", "openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3.8-27b").split(",")
    if m.strip()
]
VISION_BASE_URL = os.getenv("VISION_BASE_URL", GROQ_BASE_URL).rstrip("/")
VISION_API_KEY = os.getenv("VISION_API_KEY", "").strip() or GROQ_API_KEY
VISION_MODEL = GROQ_VISION_MODEL
VISION_FALLBACK_MODELS = [
    m.strip()
    for m in os.getenv(
        "VISION_FALLBACK_MODELS",
        "qwen/qwen3.8-27b,meta-llama/llama-4-scout-17b-16e-instruct,meta-llama/llama-4-maverick-128e-instruct",
    ).split(",")
    if m.strip()
]

LLM_CHUNK_CHARS = int(os.getenv("LLM_CHUNK_CHARS", "12000"))
LLM_MAX_RETRY = int(os.getenv("LLM_MAX_RETRY", "4"))

# [5] Text-to-Speech (Edge Neural TTS gratis + gTTS fallback)
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "edge").lower()
TTS_DEFAULT_VOICE = os.getenv("TTS_DEFAULT_VOICE", "id-ID-GadisNeural")

# [6] Text-to-Image (Pollinations gratis + Hugging Face opsional)
IMAGE_PROVIDER = os.getenv("IMAGE_PROVIDER", "pollinations").lower()
POLLINATIONS_BASE_URL = os.getenv("POLLINATIONS_BASE_URL", "https://image.pollinations.ai").rstrip("/")
POLLINATIONS_API_KEY = os.getenv("POLLINATIONS_API_KEY", "").strip()
HF_API_KEY = os.getenv("HF_API_KEY", "").strip()
HF_IMAGE_MODEL = os.getenv("HF_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell").strip()

# Batas Upload
MAX_AUDIO_MB = int(os.getenv("MAX_AUDIO_MB", "100"))
MAX_VIDEO_MB = int(os.getenv("MAX_VIDEO_MB", "45"))
MAX_IMAGE_MB = int(os.getenv("MAX_IMAGE_MB", "15"))
MAX_DOC_MB = int(os.getenv("MAX_DOC_MB", "10"))
ALLOWED_AUDIO_EXT = {".mp3", ".wav", ".m4a", ".ogg", ".webm", ".mp4", ".flac", ".aac"}
ALLOWED_VIDEO_EXT = {".mp4", ".webm", ".mov", ".mkv", ".m4v"}
ALLOWED_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
ALLOWED_DOC_EXT = {".pdf", ".txt", ".md", ".csv", ".json", ".py", ".js", ".html", ".css"}
