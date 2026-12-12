<#
.SYNOPSIS  Back up the PostgreSQL database and private files (resumes, reports).
.DESCRIPTION
  Uses pg_dump (custom format) with settings from .env. Writes to .\backups\YYYYMMDD_HHMMSS\.
  Never deletes or overwrites existing backups. Requires PostgreSQL client tools on PATH.
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$envVars = @{}
Get-Content ".env" | Where-Object { $_ -match "^\s*([A-Z_]+)\s*=\s*(.*)$" } | ForEach-Object {
    $null = $_ -match "^\s*([A-Z_]+)\s*=\s*(.*)$"; $envVars[$Matches[1]] = $Matches[2].Trim()
}
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$dest = Join-Path $Root "backups\$stamp"
New-Item -ItemType Directory -Path $dest -Force | Out-Null
$env:PGPASSWORD = $envVars["DB_PASSWORD"]
$dbHost = if ($envVars["DB_HOST"]) { $envVars["DB_HOST"] } else { "127.0.0.1" }
$dbPort = if ($envVars["DB_PORT"]) { $envVars["DB_PORT"] } else { "5432" }
Write-Host "Dumping database $($envVars['DB_NAME']) ..."
& pg_dump -h $dbHost -p $dbPort -U $envVars["DB_USER"] -F c -f (Join-Path $dest "database.dump") $envVars["DB_NAME"]
if ($LASTEXITCODE -ne 0) { Write-Host "pg_dump failed." -ForegroundColor Red; exit 1 }
Remove-Item Env:\PGPASSWORD
$media = if ($envVars["PRIVATE_MEDIA_ROOT"]) { $envVars["PRIVATE_MEDIA_ROOT"] } else { Join-Path $Root "private_media" }
Compress-Archive -Path (Join-Path $media "*") -DestinationPath (Join-Path $dest "private_media.zip")
Write-Host "Backup written to $dest" -ForegroundColor Green
Write-Host "Restore: pg_restore -h HOST -U USER -d DBNAME --clean database.dump ; extract private_media.zip"
