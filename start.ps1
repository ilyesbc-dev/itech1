# Demarrage de UniPlan AI sous Windows (hors ligne). Usage : .\scripts\start.ps1  ou  .\scripts\start.ps1 -Desktop
param([switch]$Desktop)
Set-Location (Join-Path $PSScriptRoot "..")
if ($Desktop) { Set-Location desktop; npx electron .; exit }
Set-Location backend
..\.venv\Scripts\python.exe -m app.main
