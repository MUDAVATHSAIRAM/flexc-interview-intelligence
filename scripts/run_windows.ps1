<#
.SYNOPSIS  Start the development server (http://127.0.0.1:8000). Emails print in this window.
.PARAMETER Production  Serve with Waitress using production settings instead.
#>
param([switch]$Production, [int]$Port = 8000)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { Write-Host "Run scripts\setup_windows.ps1 first." -ForegroundColor Red; exit 1 }
if ($Production) {
    $env:DJANGO_SETTINGS_MODULE = "config.settings.production"
    & $venvPy manage.py collectstatic --noinput
    Write-Host "Serving with Waitress on 127.0.0.1:$Port (put IIS/nginx with HTTPS in front)." -ForegroundColor Cyan
    & (Join-Path $Root ".venv\Scripts\waitress-serve.exe") --listen=127.0.0.1:$Port --threads=8 config.wsgi:application
} else {
    Write-Host "Starting development server on http://127.0.0.1:$Port ..." -ForegroundColor Cyan
    & $venvPy manage.py runserver "127.0.0.1:$Port"
}
