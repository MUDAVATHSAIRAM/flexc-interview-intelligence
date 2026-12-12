# Automation (scheduled jobs)

| Command | What it does |
|---|---|
| `python manage.py process_email_queue` | Sends due queued emails, retries failures, recovers jobs stuck in *processing* > 15 min |
| `python manage.py check_expired_invitations` | Marks expired invitations, updates candidate status, sends expiry notice (if rule active) |
| `python manage.py generate_reminders` | Registration reminders (link rotated), upcoming-interview reminders, overdue-feedback reminders (idempotent via dedupe keys) |
| `python manage.py cleanup_tokens --days 30` | Neutralises hashes of dead invitations, deletes expired report links |
| `python manage.py run_automation` | Runs expiry → reminders → email queue in one go |

Reminder timings are configured in **Automation settings** (ReminderRule): offset hours, repeat interval and maximum count.

## Windows Task Scheduler
1. Open *Task Scheduler → Create Task*.
2. *General*: "FlexC automation", run whether user is logged on or not.
3. *Triggers*: Daily, repeat every **10 minutes** for a duration of 1 day.
4. *Actions*: Program `powershell.exe`, arguments
   `-ExecutionPolicy Bypass -File "C:\apps\flexc_interview_intelligence\scripts\run_automation_windows.ps1"`.
5. Add a second daily task for `cleanup_tokens` and one for `scripts\backup_database.ps1`.
Output is appended to `automation.log`.

PowerShell alternative:
```powershell
$a = New-ScheduledTaskAction -Execute "powershell.exe" -Argument '-ExecutionPolicy Bypass -File "C:\apps\flexc_interview_intelligence\scripts\run_automation_windows.ps1"'
$t = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName "FlexC automation" -Action $a -Trigger $t -RunLevel Highest
```

## Linux cron
```
*/10 * * * * /opt/flexc_interview_intelligence/scripts/run_automation.sh >> /var/log/flexc_automation.log 2>&1
15 2 * * *   cd /opt/flexc_interview_intelligence && .venv/bin/python manage.py cleanup_tokens
30 2 * * *   /opt/flexc_interview_intelligence/scripts/backup_database.sh
```
All jobs are safe to run concurrently or repeatedly (row locks with `skip_locked`, unique dedupe keys).
