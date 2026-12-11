<#
Tahap 11: Backup zip ke folder Backups (di luar proyek) dan verifikasi folder proyek (REVISI 2).
CATATAN KEAMANAN: Zip backup memuat .env (rahasia). Simpan pribadi, JANGAN dibagikan/di-upload.
Skrip ini TIDAK menghapus file apa pun secara otomatis tanpa persetujuan Anda.
#>

param(
    [string]$ProjectDir = (Split-Path -Parent $PSScriptRoot),
    [string]$BackupRoot = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) "Backups")
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupRoot | Out-Null

$ts = Get-Date -Format "yyyyMMdd-HHmmss"
$zipPath = Join-Path $BackupRoot "big-data-backup-$ts.zip"

# Kecualikan folder besar yang bisa dibuat ulang:
# - .venv            : dibuat ulang dari requirements.txt
# - __pycache__      : cache bytecode
# - .browser_profile : profil Chrome (ratusan MB); sesi login dibuat ulang lewat --login
$excluded = @(".venv", "__pycache__", ".browser_profile")
$itemsToZip = Get-ChildItem -Path $ProjectDir -Force | Where-Object {
    $_.Name -notin $excluded
}

Write-Host "Membuat backup ke $zipPath ..." -ForegroundColor Cyan
Compress-Archive -Path $itemsToZip.FullName -DestinationPath $zipPath -CompressionLevel Optimal
$zipSizeMB = [math]::Round((Get-Item $zipPath).Length / 1MB, 2)
Write-Host "Backup selesai: $zipPath ($zipSizeMB MB)" -ForegroundColor Green
Write-Host "PERINGATAN: Zip ini memuat .env (berisi password/token). Simpan pribadi!" -ForegroundColor Yellow

# Cek kandidat file sementara/percobaan untuk ditanyakan sebelum dihapus
Write-Host "`nKandidat folder/file sementara yang ditemukan:" -ForegroundColor Cyan
Get-ChildItem -Path $ProjectDir -Recurse -Force -ErrorAction SilentlyContinue | Where-Object {
    $_.FullName -notlike "*\.venv\*" -and (
        $_.Name -eq "__pycache__" -or $_.Name -like "Test*.Report" -or $_.Name -like "sample_test_*"
    )
} | Select-Object FullName

# Verifikasi integritas konfigurasi & import modul
Write-Host "`nMemverifikasi docker compose config ..." -ForegroundColor Cyan
Push-Location $ProjectDir
docker compose config > $null
Write-Host "docker compose config: OK" -ForegroundColor Green

Write-Host "Memverifikasi import Python (tidak boleh menyalakan server) ..." -ForegroundColor Cyan
& ".\.venv\Scripts\python.exe" -c "import scrape_all_real_maps, scraper_service; print('Import OK')"
Pop-Location
