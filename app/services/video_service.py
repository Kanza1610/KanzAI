"""
Layanan Video Auto Subtitle (Auto Caption Video):
  1. Ekstrak audio & transkrip bertimestamp via Groq Whisper
  2. Opsional terjemahkan subtitle ke bahasa tujuan tanpa merusak timestamp
  3. Hasilkan file .srt & .vtt untuk pratinjau instan di pemutar HTML5
  4. Opsional burn-in (hardsub) langsung ke video .mp4 via ffmpeg (aman untuk cloud RAM)
"""
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

import config
from services import audio_service, llm_service


def _fmt_vtt_time(detik: float) -> str:
    ms = int(round((detik - int(detik)) * 1000))
    total = int(detik or 0)
    m, s = divmod(total, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def segments_to_vtt(segmen: list[tuple[float, float, str]]) -> str:
    lines = ["WEBVTT", ""]
    for start, end, teks in segmen:
        clean = (teks or "").strip()
        if not clean:
            continue
        lines.append(f"{_fmt_vtt_time(start)} --> {_fmt_vtt_time(end)}")
        lines.append(clean)
        lines.append("")
    return "\n".join(lines)


async def translate_segments(
    segmen: list[tuple[float, float, str]],
    target_lang: str,
    provider: str = "auto",
) -> tuple[list[tuple[float, float, str]], str, str]:
    """Terjemahkan daftar segmen subtitle secara batch dengan menjaga nomor baris & timestamp."""
    if not target_lang or target_lang.lower() == "none":
        return segmen, "", ""

    non_empty = [(i, s, e, t.strip()) for i, (s, e, t) in enumerate(segmen) if t.strip()]
    if not non_empty:
        return segmen, "", ""

    translated_map: dict[int, str] = {}
    used_model, used_provider = "", ""
    batch_size = 35

    for offset in range(0, len(non_empty), batch_size):
        batch = non_empty[offset : offset + batch_size]
        numbered = "\n".join(f"[{idx}] {txt}" for idx, _, _, txt in batch)
        raw, used_model, used_provider = await llm_service.call_openai_chat(
            [
                {
                    "role": "system",
                    "content": (
                        f"Kamu adalah penerjemah subtitle video ke {target_lang}. "
                        "Terjemahkan setiap baris secara singkat, alami, dan pertahankan format persis `[nomor] teks terjemahan`. "
                        "Jangan menggabungkan atau menghilangkan nomor baris."
                    ),
                },
                {"role": "user", "content": numbered},
            ],
            capability="llm",
            provider=provider,
            temperature=0.2,
        )
        for line in raw.splitlines():
            m = re.match(r"^\s*\[(\d+)\]\s*(.+)$", line.strip())
            if m:
                translated_map[int(m.group(1))] = m.group(2).strip()

    out: list[tuple[float, float, str]] = []
    for i, (s, e, t) in enumerate(segmen):
        out.append((s, e, translated_map.get(i, t.strip())))
    return out, used_model, used_provider


def burn_subtitles_sync(src_video: str, srt_text: str, out_mp4: str) -> None:
    """
    Menempelkan subtitle langsung ke video .mp4 dengan ffmpeg.
    Menjalankan ffmpeg di direktori kerja temp agar path subtitle relatif bebas bug escape karakter.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        srt_file = tmp / "sub.srt"
        srt_file.write_text(srt_text, encoding="utf-8")

        style = (
            "FontName=DejaVu Sans,FontSize=20,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H0018181B,BorderStyle=1,Outline=2,Shadow=1,MarginV=24"
        )
        vf = f"scale='min(1280,iw)':-2,subtitles=sub.srt:force_style='{style}'"

        cmd = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(Path(src_video).resolve()),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "24",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(Path(out_mp4).resolve()),
        ]
        subprocess.run(cmd, cwd=str(tmp), check=True, timeout=240)


def save_preview_video_sync(src_video: str, ext: str) -> str:
    """Simpan video ke MEDIA_DIR (konversi cepat jika bukan mp4/webm) untuk pratinjau HTML5."""
    uid = uuid.uuid4().hex[:10]
    if ext in (".mp4", ".webm"):
        fname = f"vid_{uid}{ext}"
        shutil.copy2(src_video, config.MEDIA_DIR / fname)
        return fname

    fname = f"vid_{uid}.mp4"
    out_path = config.MEDIA_DIR / fname
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            src_video,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "25",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(out_path),
        ],
        check=True,
        timeout=180,
    )
    return fname
