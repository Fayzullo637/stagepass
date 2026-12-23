# STAGEPASS — One-Click Multi-Device Launcher (Windows PowerShell)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path "database\stagepass.db")) {
    python database\seed_data.py
}

$lanIp = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {
    $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" -and $_.PrefixOrigin -ne "WellKnown"
} | Select-Object -First 1 -ExpandProperty IPAddress)

Write-Host "============================================================" -ForegroundColor DarkGray
Write-Host "  STAGEPASS Platform Starting..." -ForegroundColor Cyan
Write-Host "  Local URL : http://127.0.0.1:8000" -ForegroundColor Green
if ($lanIp) {
    Write-Host "  Wi-Fi LAN : http://${lanIp}:8000  (Scan QR in Organizer Portal on phones!)" -ForegroundColor Yellow
}
Write-Host "============================================================" -ForegroundColor DarkGray

Start-Process "http://127.0.0.1:8000"
uvicorn backend.main:app --host 0.0.0.0 --port 8000
