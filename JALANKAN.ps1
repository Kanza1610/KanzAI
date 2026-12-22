# Script 1-Klik untuk menjalankan KanzAI di Windows PowerShell
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "     KanzAI - Proyek Akhir Cloud Computing 2026      " -ForegroundColor Cyan
Write-Host "       Elbha Aulia Kanza Prathista (23670114)        " -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "[!] File .env baru dibuat dari .env.example." -ForegroundColor Yellow
    Write-Host "    Buka file .env lalu isi STT_API_KEY, LLM_API_KEY, VISION_API_KEY dengan key Groq (gsk_...)." -ForegroundColor Yellow
    Write-Host "    Setelah disimpan, jalankan ulang script ini." -ForegroundColor Yellow
    exit 1
}

Write-Host "[1/3] Membangun image & menjalankan container Docker KanzAI..." -ForegroundColor Green
docker compose up -d --build

Write-Host "`n[2/3] Status container:" -ForegroundColor Green
docker compose ps

Write-Host "`n[3/3] Menunggu KanzAI siap di http://localhost:8000/health ..." -ForegroundColor Green
$ready = $false
for ($i = 0; $i -lt 20; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri "http://localhost:8000/health" -TimeoutSec 3
        if ($resp.app -eq "ok") {
            $ready = $true
            Write-Host "Aplikasi SEHAT! ($($resp.name) v$($resp.version))" -ForegroundColor Green
            break
        }
    } catch {
        Start-Sleep -Seconds 2
    }
}

if ($ready) {
    Write-Host "`nBuka KanzAI   : http://localhost:8000" -ForegroundColor Cyan
    Write-Host "Health check  : http://localhost:8000/health" -ForegroundColor Cyan
    Write-Host "API Swagger   : http://localhost:8000/docs" -ForegroundColor Cyan
    Start-Process "http://localhost:8000"
} else {
    Write-Host "Container belum merespons. Cek log dengan: docker compose logs -f app" -ForegroundColor Red
}
