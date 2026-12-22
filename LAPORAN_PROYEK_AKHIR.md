# LAPORAN TUGAS PROYEK AKHIR CLOUD COMPUTING 2026
## KanzAI: Aplikasi Multimodal AI Berbasis Container Docker & Cloud API

| Keterangan | Detail |
|---|---|
| **Nama Mahasiswa** | Elbha Aulia Kanza Prathista |
| **NPM** | 23670114 |
| **Mata Kuliah** | Cloud Computing |
| **Proyek** | Tugas Akhir Proyek CC 2026 — Aplikasi Berbasis AI |
| **Nama Aplikasi** | **KanzAI** |
| **Teknologi Utama** | Docker, Docker Compose, Python 3.11, FastAPI, SQLite, FFmpeg, Groq Cloud API, Edge Neural TTS, Pollinations.ai |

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
   - Menyediakan antarmuka web SPA modern (Beranda Bento Hub, glassmorphic UI, Light/Dark Mode) sekaligus REST API terdokumentasi di `/docs`.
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

## 4. Cara Pengujian & Demo

1. Jalankan container:
   ```powershell
   cd "C:\semester 7\cloud computing\PROJECT AKHIR\kanzai"
   docker compose up -d --build
   docker compose ps
   ```
2. Verifikasi endpoint kesehatan di `http://localhost:8000/health` (menghasilkan `"app": "ok"`, `"name": "KanzAI"`).
3. Buka aplikasi **KanzAI** di `http://localhost:8000`:
   - Di halaman **Beranda**, coba ketik pertanyaan di *Omni-Prompt Bar* atau klik kartu salah satu dari 7 skill AI.
   - **Audio to Text**: klik tombol **Uji Audio Contoh (`rapat-contoh.mp3`)** untuk langsung melihat transkrip bertimestamp, subtitle `.srt`, dan notulen rapat otomatis.
   - **Text to Image → Auto Caption**: generate gambar AI lalu klik **Buat Auto Caption →** untuk langsung membuatkan caption & hashtag Instagram dari gambar tersebut.
   - **Cloud Monitor**: periksa statistik permintaan dan rata-rata latensi live setiap layanan AI.
