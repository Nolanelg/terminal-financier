# Terminal Financier - one-command local launch (Windows PowerShell 5.1+ / PowerShell 7).
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1 [-Rebuild]
#
# Note: we do NOT use $ErrorActionPreference = "Stop": in Windows PowerShell 5.1 any text a native
# program writes to stderr (python, pip, npm) becomes a terminating error. Each step checks
# $LASTEXITCODE explicitly instead.
param([switch]$Rebuild)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Port = if ($env:TF_PORT) { $env:TF_PORT } else { "8000" }

function Fail($msg) {
    Write-Host ""
    Write-Host "ERREUR : $msg" -ForegroundColor Red
    exit 1
}

function Test-Cmd($name) { return [bool](Get-Command $name -ErrorAction SilentlyContinue) }

# --- 1. Find a Python >= 3.11 (py launcher first, then python) -------------------------------------
$PyCmd = $null
foreach ($candStr in @("py -3", "python", "python3")) {
    $cand = [string[]]$candStr.Split(" ")
    if (-not (Test-Cmd $cand[0])) { continue }
    $args0 = @()
    if ($cand.Length -gt 1) { $args0 = $cand[1..($cand.Length - 1)] }
    $ver = & $cand[0] @args0 -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    if ($LASTEXITCODE -eq 0 -and $ver) {
        $parts = "$ver".Trim().Split(".")
        if ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 11) { $PyCmd = $cand; break }
        Write-Host "Python $ver trouve via '$($cand -join ' ')' mais 3.11+ est requis."
    }
}
if (-not $PyCmd) {
    Fail "Python 3.11 ou plus recent introuvable. Installez-le depuis https://www.python.org/downloads (cochez 'Add Python to PATH'), puis rouvrez PowerShell."
}
Write-Host "==> Python : $($PyCmd -join ' ')"

if (-not (Test-Cmd "npm")) {
    Fail "Node.js (npm) introuvable. Installez la version LTS depuis https://nodejs.org, puis rouvrez PowerShell."
}

# --- 2. Virtualenv + backend dependencies ----------------------------------------------------------
$py = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "==> Creation de l'environnement Python (backend\.venv)"
    $venvArgs = @()
    if ($PyCmd.Length -gt 1) { $venvArgs = $PyCmd[1..($PyCmd.Length - 1)] }
    & $PyCmd[0] @venvArgs -m venv "backend\.venv"
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $py)) { Fail "impossible de creer l'environnement virtuel." }
}

# Current version of the code (changes after each `git pull`): used to redo the build steps after an update.
$Rev = ""
if (Test-Cmd "git") { $Rev = "$(git rev-parse HEAD 2>$null)".Trim() }
$RevFile = Join-Path $Root "frontend\dist\.build-rev"
$BuiltRev = ""
if (Test-Path $RevFile) { $BuiltRev = (Get-Content $RevFile -Raw).Trim() }
$Updated = ($Rev -ne "" -and $Rev -ne $BuiltRev)

& $py -c "import fastapi, uvicorn, httpx, feedparser, numpy" 2>$null
if ($LASTEXITCODE -ne 0 -or $Updated) {
    Write-Host "==> Installation / mise a jour des dependances Python"
    & $py -m pip install --disable-pip-version-check -q --upgrade pip
    & $py -m pip install --disable-pip-version-check -q -e "backend[dev]"
    if ($LASTEXITCODE -ne 0) { Fail "l'installation des dependances Python a echoue (voir les messages ci-dessus)." }
}

# --- 3. Frontend ---------------------------------------------------------------------------------
$LockStamp = "frontend\node_modules\.package-lock.json"
$NeedNpm = (-not (Test-Path "frontend\node_modules")) -or (-not (Test-Path $LockStamp)) -or `
    ((Get-Item "frontend\package-lock.json").LastWriteTime -gt (Get-Item $LockStamp -ErrorAction SilentlyContinue).LastWriteTime)
if ($NeedNpm) {
    Write-Host "==> Installation des dependances de l'interface (1 a 3 minutes)"
    Push-Location frontend
    npm ci --no-audit --no-fund
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) { Fail "npm ci a echoue (voir les messages ci-dessus)." }
}
if ($Rebuild -or $Updated -or -not (Test-Path "frontend\dist\index.html")) {
    Write-Host "==> Compilation de l'interface"
    Push-Location frontend
    npm run build
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) { Fail "la compilation de l'interface a echoue (voir les messages ci-dessus)." }
    if ($Rev -ne "") { Set-Content -Path $RevFile -Value $Rev -NoNewline }
}

# --- 4. Config & launch --------------------------------------------------------------------------
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }

Write-Host ""
Write-Host "==> Terminal Financier : http://127.0.0.1:$Port   (Ctrl+C pour arreter)" -ForegroundColor Yellow
Start-Job -ScriptBlock { param($p) Start-Sleep -Seconds 3; Start-Process "http://127.0.0.1:$p" } -ArgumentList $Port | Out-Null
Set-Location backend
& $py -m uvicorn app.main:app --host 127.0.0.1 --port $Port
