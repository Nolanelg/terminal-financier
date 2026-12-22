@echo off
REM ==========================================================================
REM  Terminal Financier - lanceur Windows (double-cliquer ce fichier)
REM  1. installe Python 3.12 et Node.js LTS s'ils manquent (via winget)
REM  2. met le projet a jour depuis GitHub (git pull)
REM  3. installe les dependances, compile l'interface au premier lancement
REM  4. demarre le terminal et ouvre http://127.0.0.1:8000
REM ==========================================================================
chcp 65001 >nul
title Terminal Financier
cd /d "%~dp0"

echo.
echo  ===========================================
echo    TERMINAL FINANCIER
echo  ===========================================
echo.

set "INSTALLED="

REM ---------- Python 3.11+ ----------
set "HASPY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul && set "HASPY=1"
if not defined HASPY python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul && set "HASPY=1"
if defined HASPY goto :check_node

echo  Python 3.11+ est introuvable : installation de Python 3.12...
where winget >nul 2>nul || goto :no_winget
winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements
if errorlevel 1 goto :install_failed
set "INSTALLED=1"

:check_node
REM ---------- Node.js ----------
where npm >nul 2>nul && goto :after_install
echo  Node.js est introuvable : installation de Node.js LTS...
echo  (Windows peut demander une autorisation : repondez Oui)
where winget >nul 2>nul || goto :no_winget
winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements
if errorlevel 1 goto :install_failed
set "INSTALLED=1"

:after_install
if not defined INSTALLED goto :update
echo.
echo  ------------------------------------------------------------
echo   Installation terminee.
echo   Fermez cette fenetre puis DOUBLE-CLIQUEZ A NOUVEAU sur
echo   "Lancer le terminal.bat" pour demarrer le terminal.
echo  ------------------------------------------------------------
echo.
pause
exit /b 0

:update
REM ---------- Mise a jour depuis GitHub (facultatif) ----------
if not exist ".git" goto :launch
where git >nul 2>nul || goto :launch
echo  Recherche de mises a jour...
git pull --ff-only --quiet
if errorlevel 1 echo  (mise a jour ignoree - le terminal demarre avec la version actuelle)

:launch
echo.
echo  Demarrage... le premier lancement prend quelques minutes.
echo  Le navigateur s'ouvrira sur http://127.0.0.1:8000
echo  Laissez cette fenetre ouverte. Pour arreter : Ctrl+C ou fermer la fenetre.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1"
echo.
echo  Le terminal s'est arrete.
pause
exit /b 0

:no_winget
echo.
echo  winget n'est pas disponible sur ce Windows. Installez a la main :
echo    - Python : https://www.python.org/downloads  (cochez "Add Python to PATH")
echo    - Node.js LTS : https://nodejs.org
echo  puis double-cliquez a nouveau sur ce fichier.
echo.
pause
exit /b 1

:install_failed
echo.
echo  L'installation automatique a echoue (voir les messages ci-dessus).
echo  Installez a la main :
echo    - Python : https://www.python.org/downloads  (cochez "Add Python to PATH")
echo    - Node.js LTS : https://nodejs.org
echo  puis double-cliquez a nouveau sur ce fichier.
echo.
pause
exit /b 1
