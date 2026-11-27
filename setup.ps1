# Windows setup (PowerShell). Needs internet once; runs offline afterwards.
Set-Location (Join-Path $PSScriptRoot "..")
python -m venv .venv
.\.venv\Scripts\pip install -r backend\requirements-dev.txt
Push-Location frontend; npm install; npm run build; Pop-Location
Push-Location desktop; npm install; Pop-Location
Write-Host "Start: cd desktop; npx electron ."
