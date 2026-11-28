# Build the Slotify Windows installer on a Windows 10/11 PC (needs Python 3.13 and Node 20 once, for building only).
# Result: desktop\dist\Slotify-1.0.0-x64-nsis.exe (installer) and desktop\dist\Slotify-1.0.0-portable.exe
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\pip install -r backend\requirements-dev.txt
Push-Location frontend; npm ci; npm run build; Pop-Location
Push-Location backend; ..\.venv\Scripts\pyinstaller slotify-backend.spec --noconfirm; Pop-Location
Push-Location desktop; npm ci; npx electron-builder --win nsis portable --x64 --publish never; Pop-Location
Write-Host "Installer ready in desktop\dist"
