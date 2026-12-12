<#
.SYNOPSIS
  One-time local setup for FlexC Interview Intelligence on Windows.
.DESCRIPTION
  - Checks Python availability (3.10+)
  - Creates .venv and installs requirements
  - Creates .env from .env.example if missing (never overwrites)
  - Generates a development secret key in a NEW .env only
  - Checks the PostgreSQL connection, then runs migrations and loads the initial templates
  Never deletes databases or overwrites existing environment files.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
Write-Host "== FlexC Interview Intelligence - Windows setup ==" -ForegroundColor Cyan

# 1. Python
$py = $null
foreach ($cand in @("py -3.12", "py -3", "python")) {
    try {
        $ver = & cmd /c "$cand --version" 2>$null
        if ($LASTEXITCODE -eq 0 -and $ver -match "Python 3\.(\d+)") {
            if ([int]$Matches[1] -ge 10) { $py = $cand; break }
        }
    } catch { }
}
if (-not $py) { Write-Host "Python 3.10+ not found. Install from https://www.python.org/downloads/ (tick 'Add to PATH')." -ForegroundColor Red; exit 1 }
Write-Host "Using $py ($ver)"

# 2. Virtual environment
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment .venv ..."
    & cmd /c "$py -m venv .venv"
}
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
& $venvPy -m pip install --upgrade pip | Out-Null
Write-Host "Installing requirements ..."
& $venvPy -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Write-Host "pip install failed." -ForegroundColor Red; exit 1 }

# 3. Environment file
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    $secret = & $venvPy -c "import secrets; print(secrets.token_urlsafe(50))"
    (Get-Content ".env") -replace "^DJANGO_SECRET_KEY=.*", "DJANGO_SECRET_KEY=$secret" | Set-Content ".env" -Encoding UTF8
    Write-Host ".env created. Edit DB_PASSWORD (and DEMO_PASSWORD) before continuing if needed." -ForegroundColor Yellow
} else {
    Write-Host ".env already exists - left unchanged."
}

# 4. PostgreSQL check
Write-Host "Checking PostgreSQL connection ..."
$check = @"
import os, sys
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')
import django; django.setup()
from django.db import connection
try:
    connection.ensure_connection(); print('OK', connection.vendor)
except Exception as exc:
    print('FAIL', exc); sys.exit(2)
"@
$result = $check | & $venvPy -
if ($LASTEXITCODE -ne 0) {
    Write-Host $result -ForegroundColor Red
    Write-Host "Database connection failed. Create the database/user (see docs\DATABASE_SETUP.md), update .env, then re-run this script." -ForegroundColor Yellow
    exit 2
}
Write-Host $result -ForegroundColor Green

# 5. Migrations + initial templates
& $venvPy manage.py migrate
& $venvPy manage.py load_initial_templates
& $venvPy manage.py check
Write-Host ""
Write-Host "Setup complete. Next steps:" -ForegroundColor Green
Write-Host "  .venv\Scripts\python manage.py createsuperuser     # first administrator"
Write-Host "  .venv\Scripts\python manage.py seed_demo           # optional fictional demo data"
Write-Host "  powershell -ExecutionPolicy Bypass -File scripts\run_windows.ps1"