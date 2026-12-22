"""
Multi-Provider AI Manager & Cloud Failover Router untuk KanzAI.
Menggabungkan konfigurasi default dari .env dengan override runtime di SQLite,
tanpa pernah mengekspos raw API key ke frontend.
"""
import time
from typing import Any

import httpx

import config
import database as db
from services import security

PROVIDER_CATALOG: dict[str, dict[str, Any]] = {
    "groq": {
        "id": "groq",
        "name": "Groq Cloud",
        "capabilities": ["llm", "vision", "stt"],
        "requires_key": True,
        "docs_url": "https://console.groq.com/keys",
        "key_placeholder": "gsk_...",
        "default_base_url": lambda: config.GROQ_BASE_URL,
        "default_api_key": lambda: config.GROQ_API_KEY,
        "default_llm_model": lambda: config.GROQ_LLM_MODEL,
        "default_vision_model": lambda: config.GROQ_VISION_MODEL,
        "fallback_llm": ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"],
        "fallback_vision": ["qwen/qwen3.8-27b", "meta-llama/llama-4-scout-17b-16e-instruct"],
        "extra_headers": {},
    },
    "gemini": {
        "id": "gemini",
        "name": "Google Gemini",
        "capabilities": ["llm", "vision"],
        "requires_key": True,
        "docs_url": "https://aistudio.google.com/apikey",
        "key_placeholder": "AIza...",
        "default_base_url": lambda: config.GEMINI_BASE_URL,
        "default_api_key": lambda: config.GEMINI_API_KEY,
        "default_llm_model": lambda: config.GEMINI_LLM_MODEL,
        "default_vision_model": lambda: config.GEMINI_VISION_MODEL,
        "fallback_llm": ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash", "gemini-flash-lite-latest"],
        "fallback_vision": ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash"],
        "extra_headers": {},
    },
    "openrouter": {
        "id": "openrouter",
        "name": "OpenRouter",
        "capabilities": ["llm", "vision"],
        "requires_key": True,
        "docs_url": "https://openrouter.ai/keys",
        "key_placeholder": "sk-or-v1-...",
        "default_base_url": lambda: config.OPENROUTER_BASE_URL,
        "default_api_key": lambda: config.OPENROUTER_API_KEY,
        "default_llm_model": lambda: config.OPENROUTER_LLM_MODEL,
        "default_vision_model": lambda: config.OPENROUTER_VISION_MODEL,
        "fallback_llm": [
            "openrouter/free",
            "meta-llama/llama-3.3-70b-instruct:free",
            "google/gemma-3-27b-it:free",
        ],
        "fallback_vision": ["google/gemma-3-27b-it:free", "openrouter/free"],
        "extra_headers": {
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "KanzAI",
        },
    },
    "ollama": {
        "id": "ollama",
        "name": "Ollama (Lokal / Kampus)",
        "capabilities": ["llm", "vision"],
        "requires_key": False,
        "docs_url": "https://ollama.com/library",
        "key_placeholder": "(tidak perlu API key)",
        "default_base_url": lambda: config.OLLAMA_BASE_URL,
        "default_api_key": lambda: "",
        "default_llm_model": lambda: config.OLLAMA_LLM_MODEL,
        "default_vision_model": lambda: config.OLLAMA_VISION_MODEL,
        "fallback_llm": ["qwen2.5:3b", "llama3.2", "gemma3"],
        "fallback_vision": ["llava", "llama3.2-vision"],
        "extra_headers": {},
    },
    "huggingface": {
        "id": "huggingface",
        "name": "Hugging Face",
        "capabilities": ["image"],
        "requires_key": True,
        "docs_url": "https://huggingface.co/settings/tokens",
        "key_placeholder": "hf_...",
        "default_base_url": lambda: "https://router.huggingface.co/hf-inference",
        "default_api_key": lambda: config.HF_API_KEY,
        "default_llm_model": lambda: config.HF_IMAGE_MODEL,
        "default_vision_model": lambda: "",
        "fallback_llm": ["black-forest-labs/FLUX.1-schnell", "stabilityai/stable-diffusion-xl-base-1.0"],
        "fallback_vision": [],
        "extra_headers": {},
    },
    "pollinations": {
        "id": "pollinations",
        "name": "Pollinations.ai",
        "capabilities": ["image"],
        "requires_key": False,
        "docs_url": "https://enter.pollinations.ai",
        "key_placeholder": "(opsional, gratis tanpa key)",
        "default_base_url": lambda: config.POLLINATIONS_BASE_URL,
        "default_api_key": lambda: config.POLLINATIONS_API_KEY,
        "default_llm_model": lambda: "pollinations-default",
        "default_vision_model": lambda: "",
        "fallback_llm": [],
        "fallback_vision": [],
        "extra_headers": {},
    },
}

FAILOVER_ORDER = ["groq", "gemini", "openrouter", "ollama"]


def mask_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 8:
        return "••••"
    return f"{k[:4]}••••{k[-4:]}"


def get_provider(provider_id: str) -> dict[str, Any]:
    pid = (provider_id or "").lower().strip()
    spec = PROVIDER_CATALOG.get(pid)
    if not spec:
        raise ValueError(f"Provider '{provider_id}' tidak dikenal.")

    ov = db.get_provider_override(pid) or {}
    saved_key = security.decrypt_secret(ov.get("api_key", "")) if ov.get("api_key") else ""
    api_key = saved_key or spec["default_api_key"]()
    base_url = (ov.get("base_url") or spec["default_base_url"]()).rstrip("/")
    llm_model = ov.get("llm_model") or spec["default_llm_model"]()
    vision_model = ov.get("vision_model") or spec["default_vision_model"]()

    if pid == "ollama":
        enabled = bool(ov.get("enabled", 1 if config.OLLAMA_ENABLED else 0))
    else:
        enabled = bool(ov.get("enabled", 1))

    configured = (bool(api_key) if spec["requires_key"] else True) and enabled
    key_source = "ui" if saved_key else ("env" if spec["default_api_key"]() else "none")

    return {
        "id": pid,
        "name": spec["name"],
        "capabilities": spec["capabilities"],
        "requires_key": spec["requires_key"],
        "docs_url": spec["docs_url"],
        "key_placeholder": spec["key_placeholder"],
        "api_key": api_key,
        "api_key_masked": mask_key(api_key),
        "key_source": key_source,
        "base_url": base_url,
        "llm_model": llm_model,
        "vision_model": vision_model,
        "fallback_llm": spec["fallback_llm"],
        "fallback_vision": spec["fallback_vision"],
        "extra_headers": spec["extra_headers"],
        "enabled": enabled,
        "configured": configured,
    }


def list_providers_public() -> list[dict[str, Any]]:
    items = []
    for pid in PROVIDER_CATALOG:
        p = get_provider(pid)
        safe = {k: v for k, v in p.items() if k != "api_key"}
        items.append(safe)
    return items


def resolve_provider_chain(capability: str, requested: str = "auto") -> list[dict[str, Any]]:
    """
    Menghasilkan urutan provider untuk capability ('llm' | 'vision' | 'stt' | 'image').
    - Jika requested spesifik (mis. 'gemini'), coba provider itu dulu.
      Jika AUTO_FAILOVER aktif dan provider gagal, fallback ke provider lain yang aktif.
    - Jika requested == 'auto', gunakan urutan default (DEFAULT_LLM_PROVIDER di depan).
    """
    req = (requested or "auto").lower().strip()
    if capability == "image":
        order = ["pollinations", "huggingface"]
        if config.IMAGE_PROVIDER == "huggingface":
            order = ["huggingface", "pollinations"]
    elif capability == "stt":
        order = ["groq"]
    else:
        primary = config.DEFAULT_LLM_PROVIDER if config.DEFAULT_LLM_PROVIDER in FAILOVER_ORDER else "groq"
        order = [primary, *[p for p in FAILOVER_ORDER if p != primary]]

    if req != "auto" and req in PROVIDER_CATALOG:
        selected = get_provider(req)
        if capability not in selected["capabilities"]:
            raise RuntimeError(f"Provider {selected['name']} tidak mendukung fitur {capability}.")
        if selected["requires_key"] and not selected["api_key"]:
            raise RuntimeError(
                f"API key untuk {selected['name']} belum diisi. Tambahkan di menu Provider API atau file .env."
            )
        chain = [selected]
        if config.AUTO_FAILOVER:
            for pid in order:
                if pid == req:
                    continue
                cand = get_provider(pid)
                if capability in cand["capabilities"] and cand["configured"]:
                    chain.append(cand)
        return chain

    chain = []
    for pid in order:
        cand = get_provider(pid)
        if capability in cand["capabilities"] and cand["configured"]:
            chain.append(cand)

    if not chain:
        raise RuntimeError(
            "Belum ada provider AI yang aktif. Isi minimal satu API key (Groq / Gemini / OpenRouter) "
            "di menu Provider API atau file .env."
        )
    return chain


async def test_provider(provider_id: str) -> dict[str, Any]:
    p = get_provider(provider_id)
    t0 = time.time()

    if p["requires_key"] and not p["api_key"]:
        return {"ok": False, "latency_ms": 0, "message": "API key belum diisi."}

    if p["id"] == "pollinations":
        return {"ok": True, "latency_ms": 0, "message": "Siap dipakai (gratis tanpa API key)."}

    if p["id"] == "huggingface":
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.get(
                    "https://huggingface.co/api/whoami-v2",
                    headers={"Authorization": f"Bearer {p['api_key']}"},
                )
            ms = int((time.time() - t0) * 1000)
            if r.status_code == 200:
                user = r.json().get("name") or "terverifikasi"
                return {"ok": True, "latency_ms": ms, "message": f"Terhubung sebagai {user}"}
            return {"ok": False, "latency_ms": ms, "message": f"HTTP {r.status_code}: token tidak valid."}
        except Exception as exc:
            return {"ok": False, "latency_ms": int((time.time() - t0) * 1000), "message": str(exc)}

    # OpenAI-compatible providers (Groq, Gemini, OpenRouter, Ollama)
    headers = {"Authorization": f"Bearer {p['api_key'] or 'ollama'}", **p["extra_headers"]}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(f"{p['base_url']}/models", headers=headers)
        ms = int((time.time() - t0) * 1000)
        if r.status_code == 200:
            data = r.json().get("data", [])
            return {
                "ok": True,
                "latency_ms": ms,
                "model_count": len(data),
                "message": f"Terhubung ({len(data)} model tersedia)",
            }
        return {"ok": False, "latency_ms": ms, "message": f"HTTP {r.status_code}: {r.text[:160]}"}
    except Exception as exc:
        return {"ok": False, "latency_ms": int((time.time() - t0) * 1000), "message": f"Gagal terhubung: {exc}"}
