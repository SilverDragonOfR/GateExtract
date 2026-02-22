@echo off
REM Build GATE Score Extractor .exe installer (output in dist/)
REM Run from project root: dist\build_exe.bat

cd /d "%~dp0\.."

if not exist ".venv\Scripts\activate.bat" (
    echo .venv not found. Create it with: python -m venv .venv
    exit /b 1
)
call .venv\Scripts\activate.bat

echo Building GateExtract.exe with PyInstaller (output: dist\)...
.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm dist\gateextract.spec --distpath dist --workpath build

if exist "dist\GateExtract.exe" (
    echo Done. Installer: dist\GateExtract.exe
    echo Usage: dist\GateExtract.exe [data_folder] [--output DIR] [--config FILE] -v
) else (
    echo Build failed. Check output above.
    exit /b 1
)
