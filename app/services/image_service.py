"""
Layanan Gambar AI Multi-Provider:
1. Optimasi & konversi gambar upload ke base64 JPEG (untuk Vision OCR & Auto Caption)
2. Text-to-Image via Pollinations.ai (gratis tanpa key) & Hugging Face Inference Router (FLUX.1-schnell)
   dengan failover otomatis.
"""
import asyncio
import base64
import io
import random
import urllib.parse
import uuid
from typing import Any

import httpx
from PIL import Image, ImageOps

import config
from services import provider_manager as pm

ASPECT_RATIOS: dict[str, tuple[int, int]] = {
    "1:1": (768, 768),
    "16:9": (768, 432),
    "9:16": (432, 768),
    "4:3": (768, 576),
    "3:4": (576, 768),
}


def prepare_image_base64(raw_bytes: bytes, max_dim: int = 1280) -> tuple[str, int, int]:
    with Image.open(io.BytesIO(raw_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            if img.mode == "RGBA":
                bg.paste(img, mask=img.split()[3])
            else:
                bg.paste(img.convert("RGB"))
            img = bg
        elif img.mode == "L":
            img = img.convert("RGB")

        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        w, h = img.size
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=86, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}", w, h


def _validate_image_bytes(content: bytes) -> str:
    with Image.open(io.BytesIO(content)) as im:
        im.verify()
        fmt = (im.format or "JPEG").upper()
    return ".png" if fmt == "PNG" else ".webp" if fmt == "WEBP" else ".jpg"


async def _generate_huggingface(prov: dict[str, Any], prompt: str, width: int, height: int) -> tuple[bytes, str, str]:
    model_id = prov["llm_model"] or config.HF_IMAGE_MODEL
    url = f"https://router.huggingface.co/hf-inference/models/{model_id}"
    headers = {"Authorization": f"Bearer {prov['api_key']}", "Accept": "image/png"}
    payload = {"inputs": prompt, "parameters": {"width": width, "height": height}}
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        resp = await client.post(url, headers=headers, json=payload)
    if resp.status_code != 200:
        raise RuntimeError(f"Hugging Face Image API error {resp.status_code}: {resp.text[:250]}")
    ext = _validate_image_bytes(resp.content)
    return resp.content, ext, f"Hugging Face ({model_id})"


async def _generate_pollinations(
    prov: dict[str, Any], prompt: str, width: int, height: int, seed: int
) -> tuple[bytes, str, str]:
    encoded = urllib.parse.quote(prompt, safe="")
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; KanzAI/1.1)",
        "Accept": "image/*,*/*;q=0.8",
    }
    if prov["api_key"]:
        url = (
            f"https://gen.pollinations.ai/image/{encoded}"
            f"?width={width}&height={height}&seed={seed}&nologo=true"
        )
        headers["Authorization"] = f"Bearer {prov['api_key']}"
    else:
        # Mode gratis tanpa API key: jangan kirim nologo=true karena Pollinations
        # mengembalikan HTTP 402 Payment Required jika nologo=true dipakai tanpa key.
        url = (
            f"{prov['base_url']}/prompt/{encoded}"
            f"?width={width}&height={height}&seed={seed}"
        )

    last_err = "Layanan Pollinations sedang sibuk."
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        for attempt in range(3):
            try:
                resp = await client.get(url, headers=headers)
            except httpx.RequestError as exc:
                last_err = f"Gagal terhubung ke Pollinations: {exc}"
                await asyncio.sleep(2.0)
                continue

            if resp.status_code == 200 and resp.content:
                try:
                    ext = _validate_image_bytes(resp.content)
                    return resp.content, ext, "Pollinations.ai"
                except Exception:
                    last_err = "Respons bukan gambar valid (kemungkinan batas rate-limit)."
            elif resp.status_code == 402:
                # Jika memakai key tapi kuota/fitur berbayar ditolak, fallback sekali ke URL gratis standar
                if prov["api_key"] and "gen.pollinations.ai" in url:
                    url = (
                        f"{prov['base_url']}/prompt/{encoded}"
                        f"?width={width}&height={height}&seed={seed}"
                    )
                    headers.pop("Authorization", None)
                    continue
                last_err = (
                    "Pollinations mengembalikan HTTP 402 (butuh API key / kuota). "
                    "Tambahkan key gratis dari enter.pollinations.ai atau token Hugging Face di menu Provider API."
                )
            elif resp.status_code in (429, 502, 503, 520, 524, 530):
                last_err = (
                    f"Server gambar gratis sedang padat ({resp.status_code}). "
                    "Tunggu 15-30 detik atau tambahkan token Hugging Face di menu Provider API."
                )
            else:
                last_err = f"Pollinations error {resp.status_code}: {resp.text[:200]}"

            if attempt < 2:
                await asyncio.sleep(3.0 * (attempt + 1))

    raise RuntimeError(last_err)


async def generate_image(
    final_prompt: str,
    aspect_ratio: str = "1:1",
    seed: int | None = None,
    provider: str = "auto",
) -> dict[str, Any]:
    width, height = ASPECT_RATIOS.get(aspect_ratio, (768, 768))
    actual_seed = seed if (seed is not None and seed >= 0) else random.randint(1, 999999)

    chain = pm.resolve_provider_chain("image", provider)
    errors: list[str] = []
    img_bytes, ext, provider_label, used_id = b"", ".jpg", "", ""

    for prov in chain:
        try:
            if prov["id"] == "huggingface":
                img_bytes, ext, provider_label = await _generate_huggingface(prov, final_prompt, width, height)
            else:
                img_bytes, ext, provider_label = await _generate_pollinations(
                    prov, final_prompt, width, height, actual_seed
                )
            used_id = prov["id"]
            break
        except Exception as exc:
            errors.append(f"{prov['name']}: {exc}")

    if not img_bytes:
        raise RuntimeError(" | ".join(errors) or "Gagal menghasilkan gambar.")

    filename = f"img_{uuid.uuid4().hex[:10]}{ext}"
    out_path = config.MEDIA_DIR / filename
    out_path.write_bytes(img_bytes)

    with Image.open(out_path) as im:
        real_w, real_h = im.size

    return {
        "filename": filename,
        "image_url": f"/media/{filename}",
        "width": real_w,
        "height": real_h,
        "seed": actual_seed,
        "provider": provider_label,
        "provider_id": used_id,
        "size_kb": round(len(img_bytes) / 1024, 1),
    }
