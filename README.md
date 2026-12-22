# KanzAI — Aplikasi Multimodal AI Berbasis Cloud & Docker

**Tugas Proyek Akhir Cloud Computing 2026**
Dikembangkan oleh **Elbha Aulia Kanza Prathista (NPM 23670114)** sebagai pengembangan penuh dari studi kasus praktikum `notulen-rapat-ai` (FastAPI + Docker + OpenAI-compatible Cloud API).

- **Live Cloud Demo (Azure Container Apps · Japan East):** [https://kanzai.ashyground-76c54bbc.japaneast.azurecontainerapps.io/](https://kanzai.ashyground-76c54bbc.japaneast.azurecontainerapps.io/)
- **Swagger API Docs (Live):** [https://kanzai.ashyground-76c54bbc.japaneast.azurecontainerapps.io/docs](https://kanzai.ashyground-76c54bbc.japaneast.azurecontainerapps.io/docs)
- **Container Image (GHCR Public):** `ghcr.io/kanza1610/kanzai:latest`
- **Repository GitHub & CI/CD:** [https://github.com/Kanza1610/KanzAI](https://github.com/Kanza1610/KanzAI)

---

## Fitur Lengkap (7 Skill AI + Beranda Studio & Cloud Monitor)

| No | Skill / Tema | Fitur Utama | API / Engine (Gratis) |
|---|---|---|---|
| **1** | **Chatbot LLM (Wajib)** | **Streaming real-time (SSE)** kata-per-kata, **lampiran PDF/dokumen**, 5 Persona, pilih provider & model live, riwayat sesi persisten SQLite, ekspor `.md`, input suara (Mic→STT), & tombol bacakan balasan (TTS) | **Groq / Gemini / OpenRouter / Ollama** (Auto-Failover) |
| **2** | **Audio to Text** | Upload audio/video (`.mp3`, `.wav`, `.m4a`, `.ogg`, `.webm`, `.mp4`), rekam mikrofon langsung dengan indikator gelombang suara, kompresi otomatis `ffmpeg`, transkrip bertimestamp, ekspor `.srt`, & **Notulen Rapat Otomatis** (*map-reduce*) | **Groq Whisper** (`whisper-large-v3-turbo`) + LLM |
| **3** | **Text to Audio (TTS)** | Konversi teks ke suara neural MP3 (12 suara: Indonesia Gadis/Ardi, Inggris, Jepang, Korea, Mandarin, Arab, Prancis, Jerman, Spanyol), atur kecepatan & nada, pemutar audio + unduh `.mp3` | **Edge Neural TTS** (`edge-tts`, gratis tanpa API key) + fallback **gTTS** |
| **4** | **Translate Multi Language** | Terjemahan 16+ bahasa (termasuk **Bahasa Indonesia, Jawa, Sunda**, Inggris, Jepang, Korea, Arab, Mandarin, dll.), pilih gaya bahasa (Natural/Formal/Santai/Akademik/Bisnis), deteksi bahasa otomatis, cara baca/romanisasi, catatan nuansa, & tombol Dengarkan (TTS) | **Groq LLM** |
| **5** | **Image to Text (Vision & OCR)** | Unggah gambar/dokumen/diagram/screenshot → pilih 4 mode: **OCR Ekstrak Teks**, **Deskripsi Detail**, **Analisis Teknis/Kode**, atau **Tanya Jawab Gambar (VQA)**; otomatis dioptimasi dengan Pillow | **Groq Vision** (`qwen/qwen3.8-27b` + auto-fallback) |
| **6** | **Text to Image** | Generate gambar AI dari prompt Bahasa Indonesia/Inggris, 8 gaya visual (Fotorealistik, Digital Art, Anime/Ghibli, 3D Isometric, Cyberpunk, Watercolor, Pixel Art, Minimalis), 5 rasio aspek, kontrol seed, **AI Prompt Enhancer** via LLM, & tombol kirim langsung ke Auto Caption | **Pollinations.ai** (gratis tanpa API key) + opsional Hugging Face |
| **7** | **Auto Caption** | **Mode Subtitle Video:** upload `.mp4`/`.webm` → subtitle `.srt`/`.vtt`, pratinjau HTML5, terjemahan otomatis, & burn-in `.mp4` via `ffmpeg`. **Mode Caption Sosmed:** 3 variasi caption, CTA, tagar, & Alt-Text dari foto | **Groq Whisper + Vision & LLM** |
| **8** | **Arena Model** | Bandingkan jawaban, latensi, dan kecepatan (`kar/dtk`) **Groq vs Google Gemini vs OpenRouter** secara paralel + ekspor tabel benchmark `.md` | Multi-Provider Paralel |
| **+** | **Keamanan, CI/CD & Cloud Scaling** | Enkripsi Fernet untuk API key di SQLite, proteksi **Admin PIN** opsional, rate limiter per-IP, dukungan `$PORT` dinamis (Cloud Run / HF Spaces), demo **Nginx Load Balancer (`docker-compose.scale.yml`)**, dan **GitHub Actions CI/CD** — lihat [DEPLOY_CLOUD.md](DEPLOY_CLOUD.md) | Docker + Nginx + GitHub Actions |

---

## Arsitektur Multi-Provider & Auto-Failover

KanzAI mendukung banyak provider AI sekaligus yang dapat dipilih per-modul maupun dijalankan dalam mode **Auto (Failover)** — bila kuota provider utama sedang penuh/limit, sistem otomatis berpindah ke provider cadangan yang aktif:

| Provider | Modul yang Didukung | Cara Mendapatkan API Key |
|---|---|---|
| **Groq Cloud** *(default)* | Chatbot LLM, Translate, Notulen, Audio-to-Text (Whisper), Image-to-Text, Auto Caption | Gratis di [console.groq.com/keys](https://console.groq.com/keys) |
| **Google Gemini** | Chatbot LLM, Translate, Notulen, Image-to-Text, Auto Caption | Gratis di [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |
| **OpenRouter** (`:free`) | Chatbot LLM, Translate, Notulen, Image-to-Text, Auto Caption | Gratis di [openrouter.ai/keys](https://openrouter.ai/keys) |
| **Ollama** | Chatbot LLM, Translate, Notulen, Image-to-Text *(Lokal / Server Kampus)* | Tanpa API key |
| **Pollinations.ai** | Text to Image | Gratis tanpa API key |
| **Hugging Face** | Text to Image (`FLUX.1-schnell`) | Gratis di [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens) |
| **Edge Neural TTS / gTTS** | Text to Audio (MP3) | Gratis tanpa API key |

> **Manajemen Key di Web:** Selain lewat `.env`, Anda bisa menambah, menguji koneksi (*Test Connection*), dan mengganti model tiap provider langsung dari menu **Provider API** di web tanpa perlu rebuild container.

## Arsitektur Sistem & Cloud CI/CD

```
  [Git Push (main)] ──► [GitHub Actions CI/CD] ──► [GHCR: ghcr.io/kanza1610/kanzai:latest]
                           (Syntax + Build + /health)                │
                                                                     ▼
  [Browser / HP] ──HTTPS──► [Microsoft Azure Container Apps (Japan East · 1 vCPU · 2 GiB · Scale 0-1)]
                                 │  (atau Lokal: Docker Compose http://localhost:8000)
                                 ├──► Secrets ─► Azure Container Apps Secrets (GROQ, GEMINI, OPENROUTER, PIN)
                                 ├──► HTTPS ──► Groq Cloud / Google Gemini / OpenRouter (Auto-Failover)
                                 ├──► HTTPS ──► Edge Neural TTS / gTTS (Gratis tanpa key)
                                 ├──► HTTPS ──► Pollinations.ai / Hugging Face (Text-to-Image gratis)
                                 └──► Storage ► SQLite + Media Output (/data · Volume lokal / Ephemeral cloud)
```

---

## Cara Instalasi & Menjalankan (Docker)

### 1. Dapatkan API Key Gratis dari Groq
1. Buka **[https://console.groq.com/keys](https://console.groq.com/keys)** dan login (bisa memakai akun Google, gratis tanpa kartu kredit).
2. Klik **Create API Key**, beri nama misalnya `kanzai`.
3. Salin key yang diawali `gsk_...` dan simpan secara aman. **Jangan pernah mengunggah file `.env` ke GitHub atau chat publik.**

### 2. Siapkan File `.env`
Buka terminal di dalam folder `kanzai`:

```powershell
# Windows PowerShell
Copy-Item .env.example .env
```
```bash
# Linux / macOS
cp .env.example .env
```

Buka file `.env` lalu isi baris berikut dengan key Groq Anda (tanpa tanda kutip dan tanpa spasi di sekitar `=`):
```env
STT_API_KEY=gsk_isi_key_groq_anda
LLM_API_KEY=gsk_isi_key_groq_anda
VISION_API_KEY=gsk_isi_key_groq_anda
```

### 3. Bangun Image & Jalankan Container
```powershell
docker compose up -d --build
```
Atau di Windows cukup jalankan script 1-klik:
```powershell
.\JALANKAN.ps1
```

### 4. Cek Status & Kesehatan Aplikasi
```powershell
docker compose ps
```
Pastikan kolom `STATUS` untuk `kanzai-app` menunjukkan **`Up` (healthy)**.

Akses melalui browser:
- Aplikasi Web **KanzAI**: **http://localhost:8000**
- Health Check: **http://localhost:8000/health**
- Dokumentasi API (Swagger): **http://localhost:8000/docs**

---

## Perintah Docker Berguna

```powershell
docker compose ps                    # Cek status container
docker compose logs -f app           # Lihat log aplikasi secara live
docker stats                         # Pantau pemakaian CPU & RAM container
docker compose down                  # Hentikan container (data volume tetap aman)
docker compose down -v               # Hentikan container dan hapus volume data
```

### Mode Hybrid / Lokal (Opsional dengan Ollama)
```powershell
docker compose -f docker-compose.lokal.yml up -d --build
```
