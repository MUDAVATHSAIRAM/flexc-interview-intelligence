# Sequential interviews

## Separate local demo

Use `--settings=config.settings.demo` for every demo command. This selects db.sqlite3, private_media/sqlite_demo, localhost and console email even when .env selects PostgreSQL. The demo is for local use only. The normal settings still select your existing database. Never deploy the demo settings.

```powershell
.\.venv\Scripts\python.exe manage.py migrate --settings=config.settings.demo
.\.venv\Scripts\python.exe manage.py seed_demo --settings=config.settings.demo
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --settings=config.settings.demo
```

Sign in as hr@flexc.example with the configured DEMO_PASSWORD. The seed command leaves existing credentials unchanged.

If another server uses port 8000, run the SQLite demo on a dedicated port. Use the same port for generated links and the server in this PowerShell session.

```powershell
$env:FLEXC_DEMO_PORT = "8001"
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001 --settings=config.settings.demo
```

## Windows upgrade for an existing database

Use the existing virtual environment. Check which database your shell selects before migrating. DB_ENGINE in the process takes precedence over .env. A missing DB_ENGINE defaults to PostgreSQL. Stop application workers and automation for the upgrade. Back up the selected database and private_media. For SQLite, copy the closed database including any sidecars. For PostgreSQL use the project's database backup procedure. Keep the backup until reconciliation is complete.

```powershell
.\.venv\Scripts\python.exe manage.py shell -c "from django.conf import settings; print(settings.DB_ENGINE)"
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py migrate --plan
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Keep the demo settings active for demo commands so the database and private storage stay paired. Leave production on PostgreSQL. Windows PDF generation uses the existing WeasyPrint DLL configuration.

## Data compatibility

Candidates 0003 adds an interview outcome independent of the existing registration, assessment and delivery status. Evaluations 0003 extends feedback. Interviews 0002 extends InterviewRound, adds CandidateRound and RoundDecision and flags duplicate active sequences. Interviews 0003 pins the currently published template for existing requisitions and initializes unambiguous first-round work. Invitation-only records wait for registration. No historical round approvals are inferred. The original assignments, schedules, feedback, lifecycle statuses, snapshots and files stay in place.

HR should filter Candidates by **Legacy · manual review required**. Review historical schedules, submitted templates, assessments and reports against the requisition. Ambiguous records, later-round work, closed applications and historical approvals remain frozen. Authorized staff retain access to historical files. New approvals, deliveries and interviews on flagged records require reconciliation. There is no automatic reconciliation or unlock button. Record the evidence and decision in HR notes, then use a separately reviewed data migration for any exceptional mapping. For a fresh process, create a new requisition. Correct duplicate sequences or missing template configuration before accepting new registrations. Do not roll back populated workflow tables to repair data.

## Walkthrough

1. As authorized HR, create a requisition. Set the total and complete every row in sequence. Choose a published matrix per round. Later template publication preserves pinned versions. The workflow locks at first registration. All assignments count toward completion even when more than the configured minimum are assigned.
2. Register manually with a PDF or send a temporary invitation. On the candidate profile check Round 1 and the locked future rounds. Set an active, approval-enabled Panel Lead if needed. Keep a lead-only reviewer off that round's panel.
3. Assign the minimum panel or more before scheduling. A configured feedback deadline replaces the provisional due date when scheduled. Use a future local date, time zone and mode. Save drafts from My interviews. At or after the scheduled start, the interviewer can confirm completion by submitting valid feedback as soon as the interview finishes. The first submission completes the schedule. All assigned interviewers must submit before the round goes to review. Intermediate recommendations have no decision authority.
4. In Round Approvals, review individual evidence and disagreements. Open /interviews/approvals/ and /interviews/approvals/<stage-id>/ to review. HR needs approval permission, as does the assigned Panel Lead. Administrators act as HR. The configured authority and own-evaluation exclusion apply. Every decision needs a private reason. Enter a separate customer summary if suitable. Hold requires a justified resume. Clarification reopens selected feedback with separate shared instructions. Reassessment archives all submissions and needs a fresh schedule. Original versions remain in feedback revisions.
5. Approve and verify only the next round opens. Repeat through final approval. To demonstrate early termination, reject at any review, check the confirmation and confirm the warning. Later rounds become Not Conducted. Open the consolidated assessment and approve the final fields separately. For a rejection choose Reject and write the authorized customer explanation. Use a final approver who did not evaluate the candidate. Generate, preview and download internal and customer PDFs. Only HR with delivery authorization or an administrator can confirm customer delivery to an authorized address.
6. The weighted score uses configured competency weights per round and excludes N/A, missing scores and unconducted rounds. The original coverage and disagreement settings apply. Analytics uses reached applications as the denominator per sequence, grouped across requisitions. Duration runs from unlocking to a terminal round decision. SQLite serializes writers with IMMEDIATE transactions. PostgreSQL uses application row locks.

## Demo and tests

```powershell
.\.venv\Scripts\python.exe manage.py seed_demo --settings=config.settings.demo
.\.venv\Scripts\python.exe manage.py test tests --settings=config.settings.test_sqlite
.\.venv\Scripts\python.exe manage.py test tests --settings=config.settings.test
```

The last command uses the configured database backend and requires test database creation rights for PostgreSQL. Use a development environment for seeding. It suppresses outbound jobs and keeps existing passwords and applications. Search Candidates for Demo Candidate. A is ready for Round 2 of 3. B is rejected in Round 2 of 4. C cleared all three rounds. B and C await final assessment approval. D awaits Round 1 approval. E is on hold. F has incomplete panel feedback. Use D for a live rejection or approval and F for the feedback gate. Rerunning the seed does not reset these scenarios.
