# FlexC Interview Intelligence
**Interview Evaluation & Candidate Assessment System** – a self-hosted Django 5.2 LTS + PostgreSQL application for
candidate registration, interviewer onboarding, interview assignment, role-specific evaluations, feedback consolidation,
human approval and customer-ready PDF reports.

## Local SQLite demonstration

Use the existing Windows virtual environment. These commands isolate the demo from PostgreSQL and route email to the console.

```powershell
.\.venv\Scripts\python.exe manage.py migrate --settings=config.settings.demo
.\.venv\Scripts\python.exe manage.py seed_demo --settings=config.settings.demo
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --settings=config.settings.demo
```

## Sequential interviews

See [Windows upgrade, migration review, demonstration and testing](docs/SEQUENTIAL_INTERVIEWS.md).
Configure the round count, pinned template versions and approval roles on each requisition.
Once the scheduled start has passed, the first valid feedback submission completes the interview
even if it finished early. HR does not need to confirm completion separately.
Open **Interviews → Round Approvals** after all interviewers submit. HR or the assigned Panel Lead
must record each decision. After completion or rejection, approve the separate final assessment
before generating reports. Customer delivery requires a further authorized confirmation.

## Quick start (Windows, VS Code)
Required software: **Python 3.12**, **PostgreSQL 14+**, **GTK3/Pango runtime** for PDFs (docs/PDF_CONFIGURATION.md), VS Code.
```powershell
# 1. PostgreSQL (psql / pgAdmin)
#    CREATE USER flexc_user WITH PASSWORD 'your-password' CREATEDB;
#    CREATE DATABASE flexc_interview OWNER flexc_user;
# 2. Setup (creates .venv, installs requirements, creates .env if missing, checks DB, migrates)
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
#    -> if the DB check fails: edit .env (DB_PASSWORD, DEMO_PASSWORD) and re-run
# 3. First administrator + optional demo data
.venv\Scripts\python manage.py createsuperuser
.venv\Scripts\python manage.py seed_demo
# 4. Run
powershell -ExecutionPolicy Bypass -File scripts\run_windows.ps1    # http://127.0.0.1:8000
```
Linux: `./scripts/setup_linux.sh` (see docs/INSTALLATION_LINUX.md).

## Demo logins (after `seed_demo`, fictional data only)
Password = `DEMO_PASSWORD` from `.env` (or the random password printed once by the command).
| Role | Email |
|---|---|
| System administrator | admin@flexc.example |
| HR administrator | hr@flexc.example |
| Panel lead | panel.lead@flexc.example |
| Interviewers | ananya.rao@flexc.example, rahul.mehta@flexc.example, sara.thomas@flexc.example |

Demo data includes six sequential scenarios and the original fictional candidates covering every stage (pending/expired/used
invitations, registered, assigned, scheduled, in progress, overdue, awaiting approval, approved, on hold) with fictional PDF resumes.

## Emails locally
Console backend: every email (with invitation/activation links) prints in the server terminal. In development the
one-time link is also flashed on screen. Optional Mailpit: docs/EMAIL_CONFIGURATION.md.

## Tests
```bash
python manage.py test tests --settings=config.settings.test --noinput
```
Run both database suites as described in the upgrade guide.

## Scheduled automation
`python manage.py run_automation` every 10 minutes (Task Scheduler / cron) – expires invitations, sends reminders,
processes the email queue. See docs/AUTOMATION_SETUP.md.

## Project structure
```
config/        settings (base/development/test/production), urls, wsgi, asgi
apps/          accounts, dashboard, customers, requisitions, candidates, interviewers, invitations, interviews,
               evaluations, assessments, reports, notifications, analytics, audit, core
templates/     base, components, authentication, hr, candidate, interviewer, panel, reports (+PDF), emails, errors
static/        css (CSS-variable branding), js, images (FlexC logo), vendor (Bootstrap, Icons, Chart.js, Inter – offline)
private_media/ resumes/, reports/ (never publicly served)
scripts/       setup/run/backup/automation for Windows & Linux
docs/          installation, database, ERD, screen flow, user guides, email, automation, PDF, deployment, security,
               testing, development guide, troubleshooting, traceability, future enhancements
tests/         Django tests, including progression and migration coverage
.vscode/       settings, launch (runserver / tests / seed / automation), recommended extensions
```

## Known limitations

* WeasyPrint on Windows needs the GTK/Pango runtime installed separately; without it, HTML previews work but PDF generation is disabled with a clear message.
* AI Architect and Agentic AI FDE competency matrices were not supplied – they are shipped as clearly marked **DRAFT** templates to be replaced in the template builder and approved by FlexC HR.
* Interview scheduling is manual (no calendar integration); emails are sent through the DB queue (no Celery).
* Automated data-retention purge is not implemented (policy documented, needs FlexC approval).

## Items requiring FlexC approval
Privacy notice text (System Administration), AI Architect / FDE competency matrices, competency descriptions, guidance and
weights, aggregation defaults (disagreement threshold 2, minimum weight coverage 60%, N/A exclusion), evidence rules
(evidence for ratings 1/2/5, 15-char minimum), reminder timings, invitation validity (48 h), report link expiry (72 h / 5
downloads), data-retention period (730 days), allowed employee email domains and email sender identity.
