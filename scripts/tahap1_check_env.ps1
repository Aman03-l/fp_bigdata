<#
Tahap 1: Cek lingkungan Windows 11 & prasyarat proyek Big Data RS Surabaya Timur (REVISI 2).
Jalankan di PowerShell: .\scripts\tahap1_check_env.ps1
#>

$ErrorActionPreference = "SilentlyContinue"
$results = @()

function Add-Check($comp, $status, $ver, $note) {
    $script:results += [PSCustomObject]@{
        Komponen = $comp
        Status   = $status
        Versi    = $ver
        Catatan  = $note
    }
}

# 1. Python & pip
$pyVer = (python --version 2>&1)
if ($LASTEXITCODE -eq 0) {
    Add-Check "Python" "ADA" "$pyVer" "Minimal Python 3.10"
} else {
    Add-Check "Python" "TIDAK" "-" "Install Python 3.10+ dari python.org"
}

$pipVer = (python -m pip --version 2>&1)
if ($LASTEXITCODE -eq 0) {
    Add-Check "pip" "ADA" "$pipVer" ""
} else {
    Add-Check "pip" "TIDAK" "-" "Pastikan pip aktif bersama Python"
}

# 2. Docker Desktop & daemon
$dockerVer = (docker --version 2>&1)
if ($LASTEXITCODE -eq 0) {
    docker ps *> $null
    if ($LASTEXITCODE -eq 0) {
        Add-Check "Docker Desktop" "ADA" "$dockerVer" "Daemon aktif"
    } else {
        Add-Check "Docker Desktop" "ADA" "$dockerVer" "Daemon BELUM hidup; buka Docker Desktop"
    }
} else {
    Add-Check "Docker Desktop" "TIDAK" "-" "Install Docker Desktop for Windows"
}

# 3. Node.js (opsional)
$nodeVer = (node --version 2>&1)
if ($LASTEXITCODE -eq 0) {
    Add-Check "Node.js" "ADA" "$nodeVer" "Opsional"
} else {
    Add-Check "Node.js" "TIDAK" "-" "Opsional, tidak wajib"
}

# 4. Google Chrome
$chromePath = "C:\Program Files\Google\Chrome\Application\chrome.exe"
if (Test-Path $chromePath) {
    $cVer = (Get-Item $chromePath).VersionInfo.ProductVersion
    Add-Check "Google Chrome" "ADA" "$cVer" "$chromePath"
} else {
    Add-Check "Google Chrome" "TIDAK" "-" "Dibutuhkan untuk render PDF Tahap 12"
}

# 5. Cek port 5433, 5678, 8086, 20128
foreach ($port in @(5433, 5678, 8086, 20128)) {
    $conn = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($conn) {
        $proc = Get-Process -Id $conn[0].OwningProcess
        Add-Check "Port $port" "TERPAKAI" "PID $($conn[0].OwningProcess)" "Proses: $($proc.ProcessName)"
    } else {
        Add-Check "Port $port" "KOSONG" "-" "Siap dipakai (20128 wajib aktif untuk 9Router)"
    }
}

# 6. Power BI Desktop (Store lalu installer; hindari WindowsApps)
$pbiStore = Get-AppxPackage *PowerBI*
$pbiExe = "C:\Program Files\Microsoft Power BI Desktop\bin\PBIDesktop.exe"
if ($pbiStore) {
    Add-Check "Power BI Desktop" "ADA" "$($pbiStore.Version)" "Versi Microsoft Store"
} elseif (Test-Path $pbiExe) {
    $pVer = (Get-Item $pbiExe).VersionInfo.ProductVersion
    Add-Check "Power BI Desktop" "ADA" "$pVer" "Versi Installer"
} else {
    Add-Check "Power BI Desktop" "TIDAK" "-" "WAJIB ADA untuk Tahap 7 & 8"
}

# 7. Cek 9Router /v1/models
try {
    $headers = @{}
    if ($env:ROUTER_API_KEY) { $headers["Authorization"] = "Bearer $($env:ROUTER_API_KEY)" }
    $models = Invoke-RestMethod -Uri "http://127.0.0.1:20128/v1/models" -Headers $headers -TimeoutSec 5
    $ids = ($models.data | ForEach-Object { $_.id }) -join ", "
    $hasTarget = $ids -match "cbai/deepseek-v4\.1-flash"
    # Catatan: ternary ?: hanya ada di PowerShell 7+, jadi pakai if/else agar
    # skrip tetap jalan di PowerShell 5.1 bawaan Windows 11.
    if ($hasTarget) { $targetNote = "Target ditemukan" } else { $targetNote = "Target tidak ada" }
    Add-Check "9Router (/v1/models)" "ADA" $targetNote "Model: $ids"
} catch {
    Add-Check "9Router (/v1/models)" "TIDAK" "-" "Pastikan 9Router aktif di port 20128"
}

$results | Format-Table -AutoSize

Write-Host "`nUntuk membuat virtual environment & memasang dependensi (jalankan setelah menyetujui):" -ForegroundColor Cyan
Write-Host "  python -m venv .venv"
Write-Host "  .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
Write-Host "  .\.venv\Scripts\python.exe -m playwright install chromium"
