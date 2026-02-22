# Build GATE Score Extractor .exe installer (output in dist/)
# Requires: Python 3.x with project dependencies installed
# Run from project root: .\dist\build_exe.ps1

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $ProjectRoot

$venvActivate = Join-Path $ProjectRoot ".venv\Scripts\Activate.ps1"
if (-not (Test-Path $venvActivate)) {
    Write-Host ".venv not found. Create it with: python -m venv .venv" -ForegroundColor Red
    exit 1
}
& $venvActivate

Write-Host "Building GateExtract.exe with PyInstaller (output: dist\)..." -ForegroundColor Cyan
& (Join-Path $ProjectRoot ".venv\Scripts\python.exe") -m PyInstaller --clean --noconfirm dist/gateextract.spec --distpath dist --workpath build

if (Test-Path "dist\GateExtract.exe") {
    Write-Host "Done. Installer: dist\GateExtract.exe" -ForegroundColor Green
    Write-Host "Usage: .\dist\GateExtract.exe [data_folder] [--output DIR] [--config FILE] [-v]" -ForegroundColor Gray
} else {
    Write-Host "Build failed. Check output above." -ForegroundColor Red
    exit 1
}
