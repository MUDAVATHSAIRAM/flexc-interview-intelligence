# Requirements traceability

| Spec § | Requirement | Implementation | Verified by |
|---|---|---|---|
| 3 | Django 5.2 LTS, PostgreSQL, Bootstrap 5, vanilla JS, Chart.js, WeasyPrint, pypdf | `requirements.txt`, `static/vendor/` (offline) | test run on PostgreSQL 17 |
| 4 | Modular monolith, services, custom user, env config | `apps/*`, `services.py`, `accounts.User`, `config/settings/*` | `manage.py check` |
| 5 | Branded responsive UI, collapsible sidebar, breadcrumbs, notifications, profile menu, tables with search/sort/filter/pagination, confirmations, loading, empty states, accessibility | `templates/base.html`, `components/*`, `static/css/main.css` (CSS variables), `static/js/main.js` | screenshots / smoke test of 130+ pages |
| 6 | Roles: Admin, HR, Interviewer, Panel lead, Candidate (no account), Customer (no account) | `User.Role` + flags, `core/permissions.py`, token portal, secure links | test_permissions |
| 7 | 25-step workflow | see SCREEN_FLOW.md; TESTING.md manual checklist | all test files |
| 8 | Screens 01–48 | URL map in SCREEN_FLOW.md | smoke test (200/302 for all) |
| 9 | Configurable versioned templates; Agentic AI Engineer competencies; AI Architect & FDE as marked drafts; 1–5 + N/A; mandatory fields; drafts; locking; authorised reopen with versions | `apps/evaluations/*`, `template_services.py` | test_evaluation |
| 10 | Consolidation: N/A excluded, averages, assessor counts, unassessed, normalised weights, coverage, disagreement threshold, no auto-decision | `apps/assessments/consolidation.py` | test_consolidation |
| 11 | Lifecycle statuses, controlled transitions, separate recommendation, activity history | `apps/candidates/workflow.py`, `FinalRecommendation`, `AuditLog` | test_approval |
| 12 | 34 entities, constraints, indexes, PROTECT, timestamps, hashed tokens, transactions, ERD | all `models.py`, migrations, DATABASE_ERD.md | migrations applied |
| 13 | Secure invitations (random, hashed, expiry, revoke, single-use, POST-only consumption, rate limits) | `apps/invitations/services.py`, `core/tokens.py`, `core/ratelimit.py` | test_invitations |
| 14 | 16+ HTML/text email templates, DB queue (statuses, retries, schedule, dedupe, stale recovery), commands, console backend | `apps/notifications/*`, `templates/emails/*` | test_notifications |
| 15 | Internal & customer PDFs, resume merge, versioning, preview, snapshot-only, invalidation, bad-PDF handling | `apps/reports/services.py`, `templates/reports/*` | test_reports (real WeasyPrint) |
| 16 | Security & privacy controls | SECURITY.md | test_permissions, test_invitations, test_reports |
| 17 | Action center, workload, recommendations, duplicate detection, coverage, disagreement, completeness, reminder rules, analytics, CSV export | dashboard, interviews.services, candidates.services, analytics | test_assignments, test_candidate_registration |
| 18 | Folder structure | as specified (+ `config/settings/test.py`, `templates/admin_portal`) | — |
| 19 | `seed_demo` idempotent, fictional, not in production, demo password | `apps/core/management/commands/seed_demo.py` | run twice: 0 new records 2nd time |
| 20 | Automated tests + manual checklist + honest results | `tests/`, TESTING.md | 95/95 passed |
| 21 | VS Code config, setup scripts | `.vscode/*`, `scripts/*` | PowerShell scripts not executed (no Windows in build env) |
| 23 | `.env.example` | `.env.example` | — |
