# Panduan Deploy Publik & Scaling Cloud — KanzAI

`app/Dockerfile` KanzAI sudah mendukung variabel lingkungan `PORT` secara dinamis, keamanan **Admin PIN** (`ADMIN_PIN`), enkripsi API key di SQLite (`KANZAI_SECRET_KEY`), dan **Rate Limiting** (`RATE_LIMIT_PER_MIN`), sehingga image Docker yang sama dapat dijalankan lokal maupun di-deploy ke cloud publik.

---

## Produksi Aktif: Microsoft Azure Container Apps + GitHub Actions GHCR

KanzAI telah aktif secara publik di **Microsoft Azure Container Apps** (Azure for Students, tanpa kartu kredit, region **Japan East / Tokyo**, 1.0 vCPU, 2.0 GiB RAM, *scale* `0–1` replika):

- **URL Publik HTTPS:** `https://kanzai.ashyground-76c54bbc.japaneast.azurecontainerapps.io/`
- **Health Endpoint:** `https://kanzai.ashyground-76c54bbc.japaneast.azurecontainerapps.io/health`
- **Registry Image:** `ghcr.io/kanza1610/kanzai:latest` *(dibangun otomatis oleh `.github/workflows/docker-ci.yml`)*

### Arsitektur Deployment Azure yang Digunakan
1. Setiap `git push` ke branch `main` memicu **GitHub Actions** (`docker-ci.yml`) untuk menjalankan validasi sintaks Python/JS, build Docker image, smoke-test `/health`, mempublikasikan image bertag unik commit SHA ke **GitHub Container Registry (GHCR)**, lalu otomatis memperbarui container Azure.
2. **Azure Container Apps** di region `japaneast` menarik langsung image dari GHCR tanpa membutuhkan Azure Container Registry (ACR Tasks), dilengkapi HTTPS TLS otomatis dan *scale-to-zero* (`--min-replicas 0 --max-replicas 1`).
3. **Alasan `max-replicas: 1` & Ephemeral Storage:** Karena KanzAI menyimpan sesi SQLite dan berkas media (`/data/media/`) pada disk lokal container, batas `max-replicas: 1` menjaga konsistensi data antar-request (menghindari file media `404` atau sesi terpecah antar-replika) sekaligus menghindari risiko *file locking/corrupt* SQLite di atas SMB (Azure Files). Saat tidak ada trafik, container tidur otomatis (riwayat bersifat *ephemeral*); untuk demo presentasi, set sementara `--min-replicas 1`.
4. **Azure Container Apps Secrets:** Seluruh API key (`GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `POLLINATIONS_API_KEY`), `ADMIN_PIN`, dan `KANZAI_SECRET_KEY` disimpan sebagai **Azure Secrets (`secretref`)** di Portal Azure (`Security → Secrets`) dan direferensikan oleh *Environment Variables* sehingga tidak pernah tampil dalam teks polos maupun masuk repository GitHub.

### Auto-Deploy Otomatis Setiap `git push` (Full CI/CD)
Workflow [.github/workflows/docker-ci.yml](.github/workflows/docker-ci.yml) sudah dilengkapi langkah **auto-deploy ke Azure Container Apps**. Cukup lakukan setup 1 kali:

1. Buat Service Principal khusus Resource Group `kanzai-jp-rg` di Azure Cloud Shell (ganti `<SUBSCRIPTION_ID>` dengan ID langganan Azure Anda):
   ```bash
   az ad sp create-for-rbac --name "kanzai-github-deploy" --role Contributor --scopes /subscriptions/<SUBSCRIPTION_ID>/resourceGroups/kanzai-jp-rg --query "{clientId:appId, clientSecret:password, tenantId:tenant, subscriptionId:'<SUBSCRIPTION_ID>'}" -o json
   ```
2. Salin seluruh output JSON `{ ... }` lalu simpan di GitHub repository → **Settings → Secrets and variables → Actions → New repository secret**:
   - **Name:** `AZURE_CREDENTIALS`
   - **Secret:** *(tempel JSON dari langkah 1)*
3. Selesai! Setelah itu setiap `git push origin main`, GitHub Actions otomatis memvalidasi kode, build Docker image bertag commit SHA (`ghcr.io/kanza1610/kanzai:<sha>`), dan memperbarui revisi live di Azure tanpa perlu membuka portal Azure lagi.

*(Atau jika ingin update manual lewat Azure Cloud Shell:)*

```bash
az containerapp update \
  --name kanzai \
  --resource-group kanzai-jp-rg \
  --image ghcr.io/kanza1610/kanzai:latest
```

---

## Opsi Alternatif 1: Render.com (Gratis Rp 0, Tanpa Kartu Kredit)

Cocok untuk mahasiswa karena **100% gratis tanpa kartu bank**, langsung mendukung `Dockerfile` KanzAI lewat file `render.yaml`, mendapat **750 jam/bulan**, **HTTPS publik** (`https://kanzai.onrender.com`), dan **auto-deploy** setiap `git push` ke GitHub.

### Langkah Deploy ke Render
1. Push folder `kanzai` ke repository GitHub Anda *(pastikan `.env` tidak ikut ter-push — sudah otomatis diabaikan oleh `.gitignore`)*.
2. Buka **[https://dashboard.render.com](https://dashboard.render.com)** lalu login dengan akun **GitHub**.
3. Klik **New +** → **Blueprint** (atau **Web Service**), lalu pilih repository `kanzai` Anda.
4. Render otomatis membaca `render.yaml` (`region: singapore`, `plan: free`, `Dockerfile: ./app/Dockerfile`).
5. Isi **Environment Variables** yang diminta:
   - `GROQ_API_KEY` = `gsk_...` *(wajib)*
   - `GEMINI_API_KEY` = `AIza...` *(opsional)*
   - `OPENROUTER_API_KEY` = `sk-or-v1-...` *(opsional)*
   - `ADMIN_PIN` = buat PIN rahasia Anda (jangan gunakan NPM/data publik) agar menu **Provider API** terkunci dari publik
   - `HF_API_KEY` = boleh dikosongkan
6. Klik **Apply / Deploy Web Service** → tunggu build ±3–5 menit → KanzAI langsung online dengan link HTTPS publik!

> **Tips saat demo:** Render Free menidurkan container setelah 15 menit tidak dipakai (*cold start* ±40–60 detik). Buka link-nya 1 menit sebelum demo di depan dosen agar sudah siap pakai.

---

## Opsi 1: Hugging Face Spaces (Gratis Tanpa Kartu Kredit — Paling Mudah & Lega)

Cocok untuk demo mahasiswa karena mendapat **2 vCPU + 16 GB RAM + HTTPS publik gratis** tanpa kartu kredit (sangat lega untuk `ffmpeg` Video Auto Subtitle).

1. Buat akun di [https://huggingface.co](https://huggingface.co) → klik **+ New Space**.
2. Isi nama Space (mis. `kanzai`), pilih SDK **Docker (Blank)**, pilih hardware **CPU basic (Free)**.
3. Upload isi folder `app/` ke repository Space (atau *push* lewat Git), pastikan `Dockerfile` berada di root Space.
4. Masuk ke menu **Settings → Variables and secrets** pada Space Anda, lalu tambahkan **Secrets**:
   - `PORT` = `7860`
   - `GROQ_API_KEY` = `gsk_...`
   - `GEMINI_API_KEY` = `AIza...` *(opsional)*
   - `OPENROUTER_API_KEY` = `sk-or-v1-...` *(opsional)*
   - `ADMIN_PIN` = `pin_rahasia_anda` *(wajib saat publik agar orang lain tidak bisa mengubah Provider API)*
   - `KANZAI_SECRET_KEY` = `string_acak_panjang`
5. Tunggu build selesai → KanzAI langsung online di `https://<username>-kanzai.hf.space`.

---

## Opsi 2: Google Cloud Run (Always Free 2 Juta Request/Bulan)

### Apakah Google Cloud Run gratis?
- **Kuota Always Free tiap bulan:** 2 juta request, 180.000 vCPU-detik, dan 360.000 GiB-detik gratis setiap bulan. Untuk demo proyek kuliah, pemakaian jauh di bawah batas gratis tersebut (**Rp 0**).
- **Syarat wajib:** Google Cloud tetap mewajibkan **akun Billing terhubung (kartu debit berlogo Visa/Mastercard atau kartu kredit)** untuk verifikasi identitas anti-bot.
- **Wajib pasang Budget Alert:** Di Google Cloud Console → **Billing → Budgets & alerts**, buat batas peringatan di angka `\$1` agar langsung dapat email bila ada lonjakan tak terduga.

### Langkah Deploy ke Google Cloud Run
1. Instal [Google Cloud CLI (`gcloud`)](https://cloud.google.com/sdk/docs/install) lalu login:
   ```powershell
   gcloud auth login
   gcloud config set project NAMA_PROJECT_GCP_ANDA
   gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
   ```
2. Deploy langsung dari folder `kanzai/app`:
   ```powershell
   cd "C:\semester 7\cloud computing\PROJECT AKHIR\kanzai\app"
   gcloud run deploy kanzai `
     --source . `
     --region asia-southeast1 `
     --allow-unauthenticated `
     --memory 2Gi `
     --cpu 2 `
     --timeout 300 `
     --max-instances 2 `
     --set-env-vars "APP_NAME=KanzAI,ADMIN_PIN=ganti_pin_anda,RATE_LIMIT_PER_MIN=30" `
     --set-env-vars "GROQ_API_KEY=gsk_...,GEMINI_API_KEY=AIza...,OPENROUTER_API_KEY=sk-or-..."
   ```
   > *(Untuk keamanan lebih tinggi di produksi, simpan API key di **Google Secret Manager** lalu pasang dengan `--set-secrets`.)*
3. Setelah selesai, `gcloud` akan menampilkan URL HTTPS publik seperti `https://kanzai-xxxx-as.a.run.app`.

---

## Opsi 3: Demo Horizontal Scaling Lokal (Nginx + 3 Container)

Untuk demonstrasi konsep **Load Balancing & Horizontal Scaling** di mata kuliah Cloud Computing:

```powershell
cd "C:\semester 7\cloud computing\PROJECT AKHIR\kanzai"
docker compose -f docker-compose.scale.yml up -d --build --scale app=3
docker compose -f docker-compose.scale.yml ps
```

Buka **http://localhost:8080/health** berulang kali — perhatikan field `"instance"` (ID container) bergantian di antara 3 container `kanzai` yang dilayani Nginx!

---

## Opsi 4: Push Image ke Docker Hub

```powershell
docker login
docker build -t USERNAME_DOCKERHUB/kanzai:latest ./app
docker push USERNAME_DOCKERHUB/kanzai:latest
```

Siapa pun dapat langsung menjalankan KanzAI dari mana saja dengan `docker pull USERNAME_DOCKERHUB/kanzai:latest`.
