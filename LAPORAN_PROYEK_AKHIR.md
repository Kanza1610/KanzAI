# LAPORAN TUGAS PROYEK AKHIR CLOUD COMPUTING 2026
## KanzAI: Aplikasi Multimodal AI Berbasis Container Docker & Cloud API

| Keterangan | Detail |
|---|---|
| **Nama Mahasiswa** | Elbha Aulia Kanza Prathista |
| **NPM** | 23670114 |
| **Mata Kuliah** | Cloud Computing |
| **Proyek** | Tugas Akhir Proyek CC 2026 — Aplikasi Berbasis AI |
| **Nama Aplikasi** | **KanzAI** |
| **URL Publik (Cloud Live)** | `https://kanzai.ashyground-76c54bbc.japaneast.azurecontainerapps.io/` |
| **Repository & Container Image** | `https://github.com/Kanza1610/KanzAI` · `ghcr.io/kanza1610/kanzai:latest` |
| **Platform Cloud & CI/CD** | Microsoft Azure Container Apps (`japaneast`, 1 vCPU / 2 GiB, Scale 0–1, Azure Secrets) + GitHub Actions CI/CD |
| **Teknologi Utama** | Docker, Docker Compose, Python 3.11, FastAPI, SQLite (Fernet), FFmpeg, Groq Cloud, Google Gemini, OpenRouter, Edge Neural TTS, Pollinations.ai |

---

## 1. Latar Belakang & Studi Kasus Referensi

Pada praktikum sebelumnya telah dipelajari aplikasi referensi **`notulen-rapat-ai`** yang menunjukkan bagaimana sebuah aplikasi AI (Speech-to-Text dengan Whisper + ringkasan notulen dengan LLM) dapat dikemas secara ringan dalam container Docker menggunakan arsitektur **Mode Ringan (Cloud API)** dan endpoint **OpenAI-compatible**.

Dari studi kasus tersebut, konsep containerization, pengelolaan konfigurasi rahasia lewat `.env`, pemrosesan media dengan `ffmpeg`, retry otomatis pada rate-limit `429`, serta algoritma *map-reduce chunking* dikembangkan lebih jauh menjadi sebuah platform **All-in-One Multimodal AI Cloud Studio** bernama **KanzAI** yang mengintegrasikan **seluruh 7 tema/skill AI** yang ditugaskan ke dalam satu layanan cloud modern yang responsif.

---

## 2. Arsitektur Cloud & Containerization

Aplikasi dirancang menggunakan pendekatan *cloud-native* dan *stateless-compute + stateful-volume*:

1. **Application Container (`kanzai-app`)**:
   - Base image ringan `python:3.11-slim` + `ffmpeg` + `curl`.
   - Menjalankan proses sebagai pengguna non-root (`appuser`) untuk keamanan container (*least privilege*).
   - Dilengkapi Docker `HEALTHCHECK` otomatis ke endpoint `GET /health`.
   - Menyediakan antarmuka web SPA bergaya editorial modern (Light/Dark Mode, responsif desktop & mobile, streaming SSE) sekaligus REST API terdokumentasi di `/docs`.
2. **Persistent Storage (`kanzai_data:/data`)**:
   - Named Docker Volume untuk menyimpan database SQLite (`kanzai.db`) dan berkas media hasil AI (`/data/media/`), sehingga riwayat percakapan, audio TTS, serta gambar hasil generate tidak hilang saat container di-restart atau di-rebuild.
3. **Multi-Provider Cloud Router & Auto-Failover (`.env` + Menu Provider API)**:
   - Seluruh API key dipisahkan dari source code melalui `.env` (masuk `.gitignore`) dan juga dapat ditambahkan/diuji secara runtime lewat menu **Provider API** (tersimpan di SQLite dalam volume container, tanpa mengekspos raw key ke frontend).
   - Karena memakai standar OpenAI-compatible (`/v1/chat/completions`), pengguna bisa memilih langsung maupun mengaktifkan **Auto-Failover** lintas provider: **Groq Cloud**, **Google Gemini**, **OpenRouter (`:free`)**, **Ollama lokal/kampus**, **Pollinations.ai**, **Hugging Face (`FLUX.1-schnell`)**, serta **Edge Neural TTS / gTTS**.

---

## 3. Implementasi 7 Skill AI Utama

1. **Chatbot LLM (Wajib)** — `/api/chat`, `/api/chat/stream`, `/api/chat/extract-doc`
   - Mendukung **streaming real-time (SSE)** kata per kata, **lampiran dokumen PDF/TXT/MD/kode** (`pypdf`) untuk tanya jawab materi kuliah, penyimpanan sesi SQLite, 5 persona, pemilih provider & model live, input suara mikrofon, dan tombol bacakan (TTS).
2. **Audio to Text (+ Notulen Rapat Otomatis)** — `/api/audio-to-text`, `/api/notulen`
   - Menerima upload file audio/video hingga 100 MB maupun rekaman mikrofon langsung dari browser dengan animasi gelombang suara. Audio besar otomatis dikompres `ffmpeg` (MP3 mono 16 kHz 32 kbps) agar sesuai batas 25 MB free tier Groq Whisper. Menghasilkan transkrip bertimestamp, file subtitle `.srt`, serta **Notulen Rapat Otomatis** menggunakan pemotongan bertahap (*map-reduce*).
3. **Text to Audio (Neural TTS)** — `/api/text-to-audio`
   - Mengubah teks hingga 4.000 karakter menjadi suara MP3 berkualitas neural dengan 12 pilihan suara multibahasa (Indonesia Gadis & Ardi, Inggris, Jepang, Korea, Mandarin, Arab, Prancis, Jerman, Spanyol), pengatur kecepatan & nada, menggunakan **`edge-tts`** (gratis, tanpa API key) serta fallback otomatis ke **`gTTS`**.
4. **Translate Multi Language** — `/api/translate`
   - Menerjemahkan 16+ bahasa (termasuk bahasa daerah **Jawa** dan **Sunda**) dengan deteksi bahasa otomatis, 5 pilihan gaya bahasa (Natural, Formal, Santai, Akademik, Bisnis), romanisasi/cara baca untuk aksara non-Latin, catatan nuansa bahasa, dan integrasi tombol Dengarkan (TTS).
5. **Image to Text (Vision & OCR)** — `/api/image-to-text`
   - Memproses gambar dengan optimasi Pillow (`EXIF transpose` + resize maks 1280px) lalu mengirim ke Groq Vision (`qwen/qwen3.8-27b`) dengan 4 mode: **OCR Ekstrak Teks**, **Deskripsi Detail**, **Analisis Teknis/Diagram/Kode**, dan **Visual Q&A**.
6. **Text to Image** — `/api/text-to-image`
   - Dilengkapi **AI Prompt Enhancer** (Groq LLM menerjemahkan dan memperkaya prompt Bahasa Indonesia menjadi prompt visual detail berbahasa Inggris), 8 preset gaya visual, 5 rasio aspek, kontrol seed, penyimpanan galeri otomatis menggunakan **Pollinations.ai** (gratis tanpa API key), serta alur lintas-modul **"Buat Auto Caption →"** langsung dari gambar yang dihasilkan.
7. **Auto Caption (Subtitle Video & Caption Sosmed)** — `/api/video-subtitle`, `/api/auto-caption`
   - **Subtitle Video Otomatis:** mengunggah video (`.mp4`/`.webm`/`.mov`/`.mkv`) untuk menghasilkan `.srt` & `.vtt` via Whisper, opsional terjemahan otomatis antarbahasa, pratinjau langsung di pemutar HTML5 `<track>`, serta *hardsub burn-in* permanen ke `.mp4` memakai `ffmpeg`.
   - **Caption Media Sosial:** menganalisis foto unggahan untuk menghasilkan 3 variasi caption siap unggah, CTA, daftar tagar, serta Alt-Text aksesibilitas.

### Fitur Nilai Tambah UI/UX, Keamanan & Cloud Computing
- **Arena Model (`/api/arena`):** Membandingkan jawaban, latensi, dan kecepatan (`kar/dtk`) Groq, Google Gemini, dan OpenRouter secara paralel lengkap dengan ekspor tabel Markdown untuk analisis laporan.
- **Keamanan Siap Deploy Publik:** Enkripsi **Fernet** untuk API key tersimpan di SQLite, proteksi **Admin PIN** (`ADMIN_PIN`) opsional untuk menu Provider API, dan *sliding-window rate limiter* per-IP.
- **Cloud-Ready & DevOps:** Dukungan variabel `$PORT` dinamis (lokal `8000`, Google Cloud Run `8080`, Hugging Face Spaces `7860`), demo *Horizontal Scaling* 3 container di belakang Nginx (`docker-compose.scale.yml`), serta pipeline CI/CD GitHub Actions (`.github/workflows/docker-ci.yml`).
- **Riwayat & Cloud Monitor (`/api/history`, `/api/telemetry`):** Memantau status container, uptime, RAM/CPU, penggunaan volume media, serta rata-rata latensi tiap modul.

---

## 4. Implementasi Cloud Deployment, CI/CD & Studi Kasus Multi-Region

Aplikasi tidak hanya berjalan lokal menggunakan Docker Compose, melainkan telah di-deploy secara publik ke **Microsoft Azure Container Apps** dengan pipeline **GitHub Actions → GitHub Container Registry (GHCR) → Azure Container Apps**:

1. **Otomasi Full CI/CD (`docker-ci.yml`)**: Setiap perubahan yang di-push ke branch `main` diuji sintaks Python (`py_compile`) dan JavaScript (`node --check`), dibangun menjadi image container Docker, diuji endpoint `/health` di dalam runner CI, dipublikasikan otomatis ke `ghcr.io/kanza1610/kanzai:<commit-sha>`, lalu langsung di-deploy otomatis ke Azure Container Apps menggunakan Service Principal terbatas pada resource group `kanzai-jp-rg`.
2. **Desain Scaling, Storage & Keamanan Cloud**:
   - *Scale-to-Zero & Konsistensi Stateful (`min: 0, max: 1`)*: Container berjalan dengan alokasi `1.0 vCPU` dan `2.0 GiB RAM`, mendukung *scale-to-zero* saat idle untuk menghemat kredit cloud (saat demo presentasi dinaikkan sementara ke `min: 1` agar bebas *cold start*). Batas `max-replicas: 1` diterapkan secara sadar karena KanzAI memakai SQLite + media lokal (`/data/media/`) sehingga mencegah sesi/file terpecah antar-replika. Untuk pengembangan *horizontal scaling* (`> 1` replika) di produksi skala besar, state perlu dipisahkan ke managed PostgreSQL + Azure Blob Storage.
   - *Ephemeral Storage vs Azure Files*: Di lokal (Docker Compose) data persisten memakai volume `kanzai_data:/data`, sedangkan di Azure Container Apps storage `/data` dibiarkan *ephemeral* karena meletakkan database SQLite di atas network share SMB (Azure Files) berisiko menyebabkan *database lock/corruption*.
   - *Secrets & Batas Ingress*: API key, `ADMIN_PIN`, dan `KANZAI_SECRET_KEY` diamankan melalui **Azure Container Apps Secrets (`secretref`)**, dipadukan dengan rate limiter `35 req/menit` per-IP. Batas timeout HTTP ingress Azure Container Apps adalah 240 detik sehingga demo media direkomendasikan memakai file audio/video ukuran ringkas (< 15 MB).
3. **Studi Kasus Cloud Engineering (Kendala Nyata & Solusi)**:
   - *Subscription Policy Restriction*: Region `southeastasia` dibatasi oleh kebijakan Azure for Students (`RequestDisallowedByAzure`); diidentifikasi melalui `az policy assignment list` (`japaneast`, `eastasia`, `indonesiacentral`, `australiaeast`, `indiasouthcentral`).
   - *ACR Tasks Restriction*: Build langsung di Azure Container Registry tidak diizinkan pada paket Student (`TasksOperationsNotAllowed`); diatasi dengan memisahkan proses build ke **GitHub Actions + GHCR**.
   - *API Geo-Restriction & Stateless Migration*: Saat diuji di region `eastasia` (Hong Kong), API Groq (`403`) dan Google Gemini (`400: User location is not supported`) memblokir trafik dari wilayah Hong Kong. Karena aplikasi bersifat *containerized* dan *stateless*, migrasi penuh ke region **`japaneast` (Tokyo)** berhasil dilakukan dalam waktu < 2 menit tanpa mengubah satu baris kode pun, dan seluruh provider langsung berfungsi normal.

---

## 5. Hasil Pengujian Live di Azure Cloud (`japaneast`)

Pengujian dilakukan langsung ke URL publik `https://kanzai.ashyground-76c54bbc.japaneast.azurecontainerapps.io/`:

| Pengujian / Modul | Provider & Model | Status | Latensi / Hasil |
|---|---|---|---|
| **Health & Cloud Info** (`GET /health`) | Azure Container Apps `japaneast` | **PASS** | `app=ok`, `v1.2.0`, 3 provider LLM aktif, `admin_pin_protected=true` |
| **Keamanan Admin PIN** (`POST /api/providers/.../test`) | Middleware `X-Admin-Pin` | **PASS** | `HTTP 403 Forbidden` tanpa PIN valid |
| **Chatbot LLM SSE Streaming** (`POST /api/chat/stream`) | Groq (`openai/gpt-oss-120b`) | **PASS** | `1.13 dtk` (132 event SSE real-time) |
| **Arena Model (Paralel 3 Provider)** (`POST /api/arena`) | Groq / Gemini / OpenRouter | **PASS** | Groq **`0.52 dtk`**, Gemini **`1.06 dtk`**, OpenRouter **`1.52 dtk`** |
| **Audio to Text + Notulen** (`rapat-contoh.mp3`) | Groq Whisper + `gpt-oss-120b` | **PASS** | `3.41 dtk` (18 segmen + 2.849 karakter notulen terstruktur) |
| **Text to Audio (Neural TTS)** | Edge Neural TTS (`id-ID-GadisNeural`) | **PASS** | Audio MP3 `29.5 KB`, gratis tanpa API key |
| **Translate Multi Language** | Groq LLM (Auto-Failover) | **PASS** | Deteksi otomatis + gaya bahasa + catatan nuansa |
| **Image to Text (OCR Vision)** | Groq Vision (`qwen/qwen3.8-27b`) | **PASS** | `3.09 dtk`, ekstraksi teks akurat |
| **Text to Image** | Pollinations.ai (+ opsional HF) | **PASS** | `9.21 dtk`, gambar `768×768 px` (`35.7 KB`) + Prompt Enhancer |
| **Auto Caption (Subtitle & Sosmed)** | Whisper + FFmpeg + Groq LLM | **PASS** | 3 variasi caption + 8 tagar & burn-in `.mp4` |

---

## 6. Cara Menjalankan Lokal & Demo

1. **Akses Langsung Cloud (Tanpa Instalasi):** buka **`https://kanzai.ashyground-76c54bbc.japaneast.azurecontainerapps.io/`** dari browser laptop maupun HP.
2. **Menjalankan Lokal dengan Docker Compose:**
   ```powershell
   cd "C:\semester 7\cloud computing\PROJECT AKHIR\kanzai"
   docker compose up -d --build
   docker compose ps
   ```
3. Verifikasi endpoint kesehatan di `http://localhost:8000/health` (menghasilkan `"app": "ok"`, `"name": "KanzAI"`).
4. Demo fitur unggulan di aplikasi **KanzAI**:
   - **Beranda & Chatbot LLM**: ketik pertanyaan langsung, lampirkan file PDF/TXT untuk tanya jawab dokumen, dan amati jawaban streaming real-time.
   - **Arena Model**: uji satu pertanyaan serentak ke Groq, Google Gemini, dan OpenRouter lalu ekspor tabel benchmark `.md`.
   - **Audio to Text**: klik tombol **Uji Audio Contoh (`rapat-contoh.mp3`)** untuk langsung melihat transkrip bertimestamp, subtitle `.srt`, dan notulen rapat otomatis.
   - **Auto Caption → Subtitle Video**: unggah video pendek untuk menghasilkan `.srt`/`.vtt`, terjemahan otomatis, dan *burn-in* `.mp4`.
   - **Text to Image → Caption Sosmed**: generate gambar AI lalu klik **Buat Caption** untuk langsung membuatkan caption & hashtag.
   - **Cloud Monitor**: periksa statistik permintaan dan rata-rata latensi live setiap layanan AI.
