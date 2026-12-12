<#
.SYNOPSIS  Run scheduled jobs once (register in Windows Task Scheduler every 10–15 minutes).
           Expires invitations, generates reminders and processes the email queue.
#>
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
$log = Join-Path $Root "automation.log"
"[$(Get-Date -Format s)] run_automation" | Out-File -Append $log
& $venvPy manage.py run_automation *>> $log
