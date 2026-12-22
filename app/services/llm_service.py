"""
Layanan LLM & Vision Multi-Provider (OpenAI-compatible) dengan Auto-Failover.
Mendukung: Groq, Google Gemini, OpenRouter (:free), dan Ollama lokal/kampus.
Dilengkapi:
- Multi-provider routing + failover otomatis saat provider utama limit/error
- Auto-retry eksponensial pada HTTP 429/503
- Auto-fallback model dalam satu provider bila model utama decommissioned
- Map-reduce chunking untuk ringkasan notulen rapat panjang
"""
import asyncio
import json
import re
import time
from typing import Any

import httpx

import config
from services import provider_manager as pm

_MODEL_CACHE: dict[str, dict[str, Any]] = {}

PERSONA_PROMPTS: dict[str, dict[str, str]] = {
    "assistant": {
        "label": "Asisten AI Umum",
        "prompt": (
            "Kamu adalah KanzAI, asisten AI cerdas, ramah, dan akurat berbahasa Indonesia "
            "(atau mengikuti bahasa pengguna). Berikan jawaban yang terstruktur, jelas, dan praktis "
            "dengan format Markdown bila membantu."
        ),
    },
    "cloud_tutor": {
        "label": "Tutor Cloud Computing",
        "prompt": (
            "Kamu adalah dosen dan praktisi Cloud Computing yang ahli di bidang Docker, Kubernetes, "
            "microservices, REST API, CI/CD, dan arsitektur AI Cloud. Jelaskan konsep secara runtut "
            "dengan analogi nyata, contoh perintah, dan best practices keamanan."
        ),
    },
    "coder": {
        "label": "Coding Mentor",
        "prompt": (
            "Kamu adalah senior software engineer yang membantu debugging, menulis kode bersih "
            "(Python, JavaScript, FastAPI, Docker, SQL), dan menjelaskan alasan desain kode secara ringkas."
        ),
    },
    "writer": {
        "label": "Penulis & Copywriter",
        "prompt": (
            "Kamu adalah editor dan copywriter profesional. Bantu menyusun artikel, laporan akademik, "
            "email resmi, dan konten kreatif dengan gaya bahasa yang enak dibaca dan persuasif."
        ),
    },
    "summarizer": {
        "label": "Analis & Peringkas",
        "prompt": (
            "Kamu adalah analis dokumen yang teliti. Ringkas teks panjang menjadi poin-poin inti, "
            "insight utama, dan daftar tindak lanjut tanpa mengarang informasi di luar teks."
        ),
    },
}

SYSTEM_PROMPT_NOTULEN = "Kamu adalah sekretaris rapat yang teliti, objektif, dan ringkas."

PROMPT_NOTULEN = """Berdasarkan {sumber} rapat di bawah, buat NOTULEN RAPAT dalam Bahasa Indonesia baku dengan format Markdown:

### 1. Topik / Agenda Rapat
### 2. Ringkasan Pembahasan
### 3. Keputusan yang Diambil
### 4. Tindak Lanjut (Tugas · Penanggung Jawab · Tenggat)
### 5. Catatan Lain

Jangan mengarang informasi yang tidak ada di {sumber}. Jika suatu bagian tidak ada, tulis "Tidak disebutkan".

Judul rapat: {judul}

{label}:
{isi}
"""

PROMPT_BAGIAN = """Berikut adalah bagian {ke} dari {total} {sumber} sebuah rapat (judul: {judul}).
Catat isi penting bagian ini dalam Bahasa Indonesia berupa poin-poin singkat, dikelompokkan menjadi:
- Pembahasan
- Keputusan
- Tindak lanjut (tugas - penanggung jawab - tenggat, jika disebutkan)
- Catatan lain

Hanya catat yang benar-benar ada di teks. Lewati kelompok yang kosong. Jangan menambahkan pembuka atau penutup.

TEKS:
{isi}
"""


def _retry_delay(resp: httpx.Response, attempt: int) -> float:
    try:
        return min(float(resp.headers.get("retry-after", "")), 20.0)
    except ValueError:
        return min(2.0 * (2**attempt), 20.0)


def _is_model_unavailable(status_code: int, text: str) -> bool:
    lower = text.lower()
    if status_code in (400, 404):
        markers = ("decommissioned", "model_not_found", "does not exist", "not found", "unsupported", "not support")
        return any(m in lower for m in markers)
    return False


def _ordered_unique(items: list[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.append(item)
    return seen


def _extract_json(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        brace = re.search(r"(\{.*\})", cleaned, re.DOTALL)
        if brace:
            cleaned = brace.group(1)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def clear_model_cache(provider_id: str | None = None) -> None:
    if provider_id:
        _MODEL_CACHE.pop(provider_id, None)
    else:
        _MODEL_CACHE.clear()


async def list_available_models(provider_id: str = "auto", force: bool = False) -> list[str]:
    pid = (provider_id or "auto").lower().strip()
    if pid == "auto":
        try:
            pid = pm.resolve_provider_chain("llm", "auto")[0]["id"]
        except Exception:
            pid = "groq"

    p = pm.get_provider(pid)
    fallback_list = _ordered_unique([p["llm_model"], *p["fallback_llm"]])

    now = time.time()
    cached = _MODEL_CACHE.get(pid)
    if not force and cached and (now - cached["ts"] < 300):
        return cached["models"]

    if p["requires_key"] and not p["api_key"]:
        return fallback_list

    try:
        headers = {"Authorization": f"Bearer {p['api_key'] or 'ollama'}", **p["extra_headers"]}
        async with httpx.AsyncClient(timeout=12) as client:
            r = await client.get(f"{p['base_url']}/models", headers=headers)
        if r.status_code == 200:
            data = r.json().get("data", [])
            ids = [str(m.get("id", "")) for m in data if m.get("id")]
            if pid == "groq":
                ids = [
                    m for m in ids
                    if not any(k in m.lower() for k in ("whisper", "guard", "orpheus", "tts", "safeguard"))
                ]
            elif pid == "openrouter":
                free_ids = [m for m in ids if m.endswith(":free") or m == "openrouter/free"]
                ids = _ordered_unique(["openrouter/free", *sorted(free_ids)[:25]])
            elif pid == "gemini":
                skip = (
                    "embedding", "live", "transcribe", "robotics", "omni",
                    "image", "nano-banana", "tts", "audio", "customtools", "2.0", "2.5",
                )
                ids = [
                    m.replace("models/", "")
                    for m in ids
                    if "gemini" in m.lower() and not any(s in m.lower() for s in skip)
                ]
                ids = sorted(ids, reverse=True)[:15]
            else:
                ids = sorted(ids)[:20]

            if ids:
                ordered = _ordered_unique([p["llm_model"], *ids])
                _MODEL_CACHE[pid] = {"ts": now, "models": ordered}
                return ordered
    except Exception:
        pass
    return fallback_list


async def call_openai_chat(
    messages: list[dict[str, Any]],
    *,
    capability: str = "llm",
    provider: str = "auto",
    model: str | None = None,
    temperature: float = 0.5,
    max_tokens: int | None = None,
    timeout: float = 180.0,
) -> tuple[str, str, str]:
    """
    Memanggil endpoint OpenAI-compatible lintas provider dengan auto-failover.
    Mengembalikan tuple: (response_text, actual_model_used, actual_provider_id).
    """
    chain = pm.resolve_provider_chain(capability, provider)
    errors: list[str] = []

    async with httpx.AsyncClient(timeout=timeout) as client:
        for idx, prov in enumerate(chain):
            pid = prov["id"]
            headers = {
                "Authorization": f"Bearer {prov['api_key'] or 'ollama'}",
                **prov["extra_headers"],
            }
            if capability == "vision":
                base_models = [prov["vision_model"], *prov["fallback_vision"]]
            else:
                base_models = [prov["llm_model"], *prov["fallback_llm"]]

            # Hanya pakai override model dari user pada provider pertama yang diminta
            candidates = _ordered_unique(
                ([model] if (idx == 0 and model) else []) + base_models
            )
            max_retries = 2 if len(chain) > 1 else config.LLM_MAX_RETRY

            for candidate in candidates:
                payload: dict[str, Any] = {
                    "model": candidate,
                    "temperature": temperature,
                    "messages": messages,
                }
                if max_tokens:
                    payload["max_tokens"] = max_tokens

                for attempt in range(max_retries + 1):
                    try:
                        resp = await client.post(
                            f"{prov['base_url']}/chat/completions",
                            headers=headers,
                            json=payload,
                        )
                    except httpx.TimeoutException:
                        errors.append(f"{pid}/{candidate}: timeout")
                        break
                    except httpx.RequestError as exc:
                        errors.append(f"{pid}: gagal terhubung ({exc})")
                        break

                    if resp.status_code == 200:
                        body = resp.json()
                        content = body["choices"][0]["message"].get("content", "")
                        if isinstance(content, list):
                            content = "".join(
                                part.get("text", "") for part in content if isinstance(part, dict)
                            )
                        cleaned = re.sub(r"<think>.*?</think>\s*", "", str(content), flags=re.DOTALL).strip()
                        return cleaned or str(content).strip(), candidate, pid

                    if resp.status_code in (429, 503) and attempt < max_retries:
                        await asyncio.sleep(_retry_delay(resp, attempt))
                        errors.append(f"{pid}/{candidate}: HTTP {resp.status_code}")
                        continue

                    if _is_model_unavailable(resp.status_code, resp.text):
                        errors.append(f"{pid}/{candidate}: model tidak tersedia")
                        break

                    # Error auth/quota pada provider ini -> lanjut failover ke provider berikutnya
                    errors.append(f"{pid} error {resp.status_code}: {resp.text[:160]}")
                    break

    raise RuntimeError("Semua provider gagal merespons: " + " | ".join(errors[-3:]))


async def stream_openai_chat(
    messages: list[dict[str, Any]],
    *,
    provider: str = "auto",
    model: str | None = None,
    temperature: float = 0.6,
):
    """
    Streaming token via OpenAI-compatible SSE (`stream: true`) dengan failover antar provider.
    Yields dict event: {"type": "meta"|"delta"|"done"|"error", ...}.
    """
    chain = pm.resolve_provider_chain("llm", provider)
    errors: list[str] = []

    for idx, prov in enumerate(chain):
        pid = prov["id"]
        headers = {
            "Authorization": f"Bearer {prov['api_key'] or 'ollama'}",
            **prov["extra_headers"],
        }
        base_models = [prov["llm_model"], *prov["fallback_llm"]]
        candidates = _ordered_unique(([model] if (idx == 0 and model) else []) + base_models)

        for candidate in candidates:
            payload = {
                "model": candidate,
                "temperature": temperature,
                "stream": True,
                "messages": messages,
            }
            emitted_any = False
            full_parts: list[str] = []
            try:
                async with httpx.AsyncClient(timeout=180.0) as client:
                    async with client.stream(
                        "POST",
                        f"{prov['base_url']}/chat/completions",
                        headers=headers,
                        json=payload,
                    ) as resp:
                        if resp.status_code != 200:
                            body_err = (await resp.aread()).decode("utf-8", errors="ignore")
                            errors.append(f"{pid}/{candidate} HTTP {resp.status_code}: {body_err[:140]}")
                            continue

                        yield {"type": "meta", "provider": pid, "model": candidate}
                        in_think = False
                        async for raw_line in resp.aiter_lines():
                            line = raw_line.strip()
                            if not line or not line.startswith("data:"):
                                continue
                            data_str = line[5:].strip()
                            if data_str == "[DONE]":
                                break
                            try:
                                chunk = json.loads(data_str)
                            except json.JSONDecodeError:
                                continue
                            choices = chunk.get("choices") or []
                            if not choices:
                                continue
                            delta = choices[0].get("delta") or {}
                            piece = delta.get("content") or ""
                            if not piece:
                                continue
                            # Filter sederhana tag <think>...</think>
                            if "<think>" in piece:
                                in_think = True
                                piece = piece.split("<think>", 1)[0]
                            if in_think:
                                if "</think>" in piece:
                                    in_think = False
                                    piece = piece.split("</think>", 1)[1]
                                else:
                                    continue
                            if piece:
                                emitted_any = True
                                full_parts.append(piece)
                                yield {"type": "delta", "content": piece}

                        if emitted_any:
                            yield {
                                "type": "done",
                                "provider": pid,
                                "model": candidate,
                                "full_text": "".join(full_parts).strip(),
                            }
                            return
            except Exception as exc:
                if emitted_any:
                    yield {
                        "type": "done",
                        "provider": pid,
                        "model": candidate,
                        "full_text": "".join(full_parts).strip(),
                    }
                    return
                errors.append(f"{pid}/{candidate}: {exc}")

    # Fallback non-streaming terakhir bila streaming gagal di semua provider
    try:
        reply_text, used_model, used_provider = await call_openai_chat(
            messages, capability="llm", provider=provider, model=model, temperature=temperature
        )
        yield {"type": "meta", "provider": used_provider, "model": used_model}
        yield {"type": "delta", "content": reply_text}
        yield {"type": "done", "provider": used_provider, "model": used_model, "full_text": reply_text}
    except Exception as exc:
        yield {"type": "error", "detail": str(exc) or " | ".join(errors[-3:])}


# ---------------- [Skill 1] Chatbot LLM ----------------
async def chat_reply(
    history: list[dict[str, str]],
    user_message: str,
    *,
    persona: str = "assistant",
    custom_system: str = "",
    provider: str = "auto",
    model: str | None = None,
    temperature: float = 0.6,
) -> tuple[str, str, str]:
    persona_cfg = PERSONA_PROMPTS.get(persona, PERSONA_PROMPTS["assistant"])
    system_text = custom_system.strip() or persona_cfg["prompt"]

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_text}]
    for item in history[-16:]:
        if item.get("role") in ("user", "assistant") and item.get("content"):
            messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": user_message})

    return await call_openai_chat(
        messages,
        capability="llm",
        provider=provider,
        model=model,
        temperature=temperature,
    )


# ---------------- [Skill 2 Bonus] Map-Reduce Notulen Rapat ----------------
def potong_teks(teks: str, maks: int) -> list[str]:
    kalimat = re.split(r"(?<=[.!?])\s+|\n+", teks.strip())
    bagian, buf = [], ""
    for k in kalimat:
        k = k.strip()
        if not k:
            continue
        while len(k) > maks:
            pos = k.rfind(" ", 0, maks)
            pos = pos if pos > 0 else maks
            if buf:
                bagian.append(buf)
                buf = ""
            bagian.append(k[:pos].strip())
            k = k[pos:].strip()
        if buf and len(buf) + 1 + len(k) > maks:
            bagian.append(buf)
            buf = k
        else:
            buf = f"{buf} {k}" if buf else k
    if buf:
        bagian.append(buf)
    return bagian


async def _ringkas_per_bagian(teks: str, sumber: str, judul: str, provider: str = "auto") -> str:
    bagian = potong_teks(teks, config.LLM_CHUNK_CHARS)
    catatan = []
    for i, isi in enumerate(bagian, 1):
        prompt = PROMPT_BAGIAN.format(ke=i, total=len(bagian), sumber=sumber, judul=judul, isi=isi)
        hasil, _, _ = await call_openai_chat(
            [
                {"role": "system", "content": SYSTEM_PROMPT_NOTULEN},
                {"role": "user", "content": prompt},
            ],
            capability="llm",
            provider=provider,
            temperature=0.2,
            timeout=300.0,
        )
        catatan.append(f"=== Bagian {i}/{len(bagian)} ===\n{hasil}")
    return "\n\n".join(catatan)


async def generate_meeting_minutes(transkrip: str, judul: str = "-", provider: str = "auto") -> tuple[str, str, str]:
    judul = judul.strip() or "-"
    if len(transkrip) <= config.LLM_CHUNK_CHARS:
        isi, sumber, label = transkrip, "transkrip", "TRANSKRIP"
    else:
        isi = await _ringkas_per_bagian(transkrip, "transkrip", judul, provider=provider)
        for _ in range(3):
            if len(isi) <= config.LLM_CHUNK_CHARS:
                break
            lebih_pendek = await _ringkas_per_bagian(isi, "catatan", judul, provider=provider)
            if len(lebih_pendek) >= len(isi):
                break
            isi = lebih_pendek
        sumber, label = "catatan per bagian", "CATATAN PER BAGIAN"

    prompt = PROMPT_NOTULEN.format(sumber=sumber, judul=judul, label=label, isi=isi)
    return await call_openai_chat(
        [
            {"role": "system", "content": SYSTEM_PROMPT_NOTULEN},
            {"role": "user", "content": prompt},
        ],
        capability="llm",
        provider=provider,
        temperature=0.2,
        timeout=300.0,
    )


# ---------------- [Skill 4] Translate Multi Language ----------------
async def translate_text(
    text: str,
    source_lang: str = "Auto-detect",
    target_lang: str = "English",
    tone: str = "Natural",
    provider: str = "auto",
) -> tuple[dict[str, Any], str, str]:
    system_prompt = (
        "Kamu adalah penerjemah profesional multibahasa (termasuk bahasa daerah Indonesia seperti "
        "Jawa dan Sunda, serta bahasa internasional). Balas HANYA dalam JSON valid tanpa teks tambahan "
        "dengan kunci persis:\n"
        '{"detected_language": "...", "translated_text": "...", '
        '"pronunciation": "...", "notes": "..."}'
    )
    user_prompt = (
        f"Bahasa sumber: {source_lang}\n"
        f"Bahasa tujuan: {target_lang}\n"
        f"Gaya bahasa / tone: {tone}\n\n"
        "Instruksi:\n"
        "1. Terjemahkan teks secara akurat, alami, dan sesuai konteks.\n"
        "2. Isi 'pronunciation' dengan romanisasi/cara baca jika bahasa tujuan memakai aksara non-Latin "
        "(Jepang, Korea, Mandarin, Arab, Rusia, Thailand), atau string kosong jika alfabet Latin.\n"
        "3. Isi 'notes' dengan catatan singkat (1-2 kalimat dalam Bahasa Indonesia) mengenai nuansa atau kosakata penting.\n\n"
        f"TEKS:\n{text}"
    )
    raw, used_model, used_provider = await call_openai_chat(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        capability="llm",
        provider=provider,
        temperature=0.2,
    )
    parsed = _extract_json(raw)
    if parsed and "translated_text" in parsed:
        return {
            "detected_language": str(parsed.get("detected_language") or source_lang),
            "translated_text": str(parsed.get("translated_text") or "").strip(),
            "pronunciation": str(parsed.get("pronunciation") or "").strip(),
            "notes": str(parsed.get("notes") or "").strip(),
        }, used_model, used_provider
    return {
        "detected_language": source_lang,
        "translated_text": raw,
        "pronunciation": "",
        "notes": "",
    }, used_model, used_provider


# ---------------- [Skill 5] Image to Text (Vision / OCR / Visual QA) ----------------
async def analyze_image(
    data_uri: str,
    mode: str = "describe",
    question: str = "",
    language: str = "Bahasa Indonesia",
    provider: str = "auto",
) -> tuple[str, str, str]:
    mode_prompts = {
        "ocr": (
            f"Ekstrak SEMUA teks yang terlihat pada gambar ini secara teliti dan akurat. "
            f"Pertahankan struktur baris, daftar, atau tabel jika ada. Jika ada teks sulit dibaca, tandai [kurang jelas]. "
            f"Berikan juga ringkasan singkat isi teks dalam {language} di bagian akhir."
        ),
        "describe": (
            f"Deskripsikan gambar ini secara menyeluruh dan terstruktur dalam {language}, meliputi: "
            f"objek utama, latar/suasana, warna dominan, teks yang terlihat (jika ada), dan konteks keseluruhan."
        ),
        "analyze": (
            f"Analisis gambar ini secara mendalam dalam {language} (cocok untuk diagram, grafik, kode program, "
            f"dokumen, atau foto teknis). Jelaskan makna, struktur, insight penting, serta kesimpulan utamanya."
        ),
        "qa": (
            f"Jawab pertanyaan pengguna berikut secara akurat berdasarkan isi gambar dalam {language}:\n"
            f"Pertanyaan: {question.strip() or 'Apa yang ada di gambar ini?'}"
        ),
    }
    instruction = mode_prompts.get(mode, mode_prompts["describe"])

    messages: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": instruction},
                {"type": "image_url", "image_url": {"url": data_uri}},
            ],
        }
    ]
    return await call_openai_chat(
        messages,
        capability="vision",
        provider=provider,
        temperature=0.3,
    )


# ---------------- [Skill 7] Auto Caption ----------------
async def generate_auto_caption(
    data_uri: str | None,
    *,
    context_text: str = "",
    platform: str = "Instagram",
    tone: str = "Menarik & Engaging",
    language: str = "Bahasa Indonesia",
    provider: str = "auto",
) -> tuple[dict[str, Any], str, str]:
    prompt = (
        f"Buatkan Auto Caption profesional untuk platform **{platform}**.\n"
        f"Tone/Gaya: {tone}\n"
        f"Bahasa output: {language}\n"
        f"Konteks tambahan dari pengguna: {context_text.strip() or 'Tidak ada, fokus pada visual gambar.'}\n\n"
        "Balas HANYA dalam JSON valid dengan struktur persis berikut:\n"
        "{\n"
        '  "visual_summary": "Ringkasan 1 kalimat tentang isi visual / topik",\n'
        '  "alt_text": "Deskripsi alt-text aksesibilitas yang jelas & singkat",\n'
        '  "captions": [\n'
        '    {"style": "Singkat & Punchy", "text": "...", "cta": "..."},\n'
        '    {"style": "Sedang & Engaging", "text": "...", "cta": "..."},\n'
        '    {"style": "Storytelling & Detail", "text": "...", "cta": "..."}\n'
        "  ],\n"
        '  "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5", "#tag6", "#tag7", "#tag8"]\n'
        "}"
    )

    if data_uri:
        messages: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            }
        ]
        raw, used_model, used_provider = await call_openai_chat(
            messages,
            capability="vision",
            provider=provider,
            temperature=0.7,
        )
    else:
        raw, used_model, used_provider = await call_openai_chat(
            [
                {"role": "system", "content": "Kamu adalah social media strategist kreatif."},
                {"role": "user", "content": prompt},
            ],
            capability="llm",
            provider=provider,
            temperature=0.7,
        )

    parsed = _extract_json(raw)
    if parsed and isinstance(parsed.get("captions"), list):
        return {
            "visual_summary": str(parsed.get("visual_summary") or ""),
            "alt_text": str(parsed.get("alt_text") or ""),
            "captions": parsed.get("captions") or [],
            "hashtags": parsed.get("hashtags") or [],
        }, used_model, used_provider

    return {
        "visual_summary": "Caption berhasil dibuat.",
        "alt_text": context_text or "Gambar unggahan pengguna",
        "captions": [{"style": "Hasil Utama", "text": raw, "cta": ""}],
        "hashtags": [],
    }, used_model, used_provider


# ---------------- Helper Prompt Enhancer untuk Text-to-Image ----------------
STYLE_SUFFIXES: dict[str, str] = {
    "realistic": "ultra realistic photography, 85mm lens, natural lighting, sharp focus, high detail",
    "digital_art": "vibrant digital illustration, artstation trending, rich colors, cinematic lighting, highly detailed",
    "anime": "anime style illustration, studio ghibli aesthetic, clean lineart, soft luminous lighting, scenic",
    "3d_isometric": "3D isometric render, blender octane render, smooth clay materials, soft studio lighting, clean composition",
    "cyberpunk": "cyberpunk futuristic scene, neon lights, rain reflections, atmospheric fog, cinematic framing",
    "watercolor": "delicate watercolor painting on textured paper, soft brushstrokes, harmonious pastel colors",
    "pixel_art": "crisp retro pixel art, 16-bit game aesthetic, vibrant palette, clean pixel edges",
    "minimalist": "minimalist modern poster design, clean geometric shapes, balanced negative space, flat vector aesthetic",
}


async def enhance_image_prompt(
    prompt: str, style: str = "realistic", negative_prompt: str = "", provider: str = "auto"
) -> str:
    style_desc = STYLE_SUFFIXES.get(style, STYLE_SUFFIXES["realistic"])
    try:
        enhanced, _, _ = await call_openai_chat(
            [
                {
                    "role": "system",
                    "content": (
                        "You are an expert AI image prompt engineer. Translate the user's idea into a vivid, "
                        "concise English image generation prompt (max 50 words). Output ONLY the final prompt text "
                        "without quotes, explanations, or prefixes."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Idea: {prompt}\n"
                        f"Style direction: {style_desc}\n"
                        f"Avoid: {negative_prompt or 'blurry, low quality, distorted'}"
                    ),
                },
            ],
            capability="llm",
            provider=provider,
            temperature=0.6,
            timeout=45.0,
        )
        cleaned = enhanced.strip().strip('"').strip("'")
        if len(cleaned) >= 8:
            return cleaned
        return f"{prompt}, {style_desc}"
    except Exception:
        return f"{prompt}, {style_desc}"
