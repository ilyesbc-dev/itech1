@echo off
title Slotify - Application Desktop
color 0B
setlocal
cd /d "%~dp0"

:: Prevent Electron from running as pure Node if invoked from an IDE environment
set ELECTRON_RUN_AS_NODE=

echo.
echo ============================================================
echo           Slotify - Planification Universitaire
echo                   Application Desktop
echo ============================================================
echo.

if "%1"=="--web" goto web_mode

:: 0. Fermer d'anciens processus orphelins (electron ou port 8765) pour eviter tout conflit de verrou
for /f "tokens=5" %%a in ('netstat -aon 2^>nul ^| findstr ":8765" ^| findstr "LISTENING"') do (
    taskkill /F /PID %%a >nul 2>&1
)
taskkill /F /IM electron.exe >nul 2>&1

:: 1. Check Python
if not exist ".venv\Scripts\python.exe" (
    python --version >nul 2>&1
    if %ERRORLEVEL% NEQ 0 (
        echo [ERREUR] Python n'est pas installe ou n'est pas dans le PATH.
        echo Veuillez installer Python 3.10+ en cochant "Add Python to PATH".
        pause
        exit /b 1
    )
    echo [INITIALISATION] Configuration initiale de l'environnement Python...
    python -m venv .venv
    if %ERRORLEVEL% NEQ 0 (
        echo [ERREUR] Impossible de creer le virtualenv Python.
        pause
        exit /b 1
    )
    echo [INSTALLATION] Installation des dependances Python...
    .venv\Scripts\pip.exe install -r backend\requirements.txt
    if %ERRORLEVEL% NEQ 0 (
        echo [ERREUR] Echec de l'installation des dependances backend.
        pause
        exit /b 1
    )
)

:: 2. Check Node.js
node --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERREUR] Node.js n'est pas installe.
    echo Veuillez installer Node.js LTS depuis https://nodejs.org
    pause
    exit /b 1
)

:: 3. Build frontend if missing
if not exist "frontend\dist\index.html" (
    echo [FRONTEND] Compilation de l'interface graphique...
    cd frontend
    if not exist "node_modules" call npm install
    call npm run build
    cd ..
)

:: 4. Install Desktop dependencies if missing
if not exist "desktop\node_modules\electron" (
    echo [DESKTOP] Installation d'Electron...
    cd desktop
    call npm install
    cd ..
)

:: 5. Launch Desktop Application
echo.
echo Demarrage de Slotify...
echo La fenetre de l'application va s'ouvrir.
echo.
cd desktop
call npx electron .
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ATTENTION] La fenetre Electron s'est fermee.
    echo Vous pouvez aussi acceder a la version web avec : LANCER.bat --web
    pause
)
exit /b 0

:web_mode
for /f "tokens=5" %%a in ('netstat -aon 2^>nul ^| findstr ":8765" ^| findstr "LISTENING"') do (
    taskkill /F /PID %%a >nul 2>&1
)
echo.
echo Mode Web : demarrage du serveur backend sur http://127.0.0.1:8765
echo.
cd backend
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:8765"
"..\.venv\Scripts\python.exe" -m app.main
pause
exit /b 0
