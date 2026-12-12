# Project architecture

A modular Django 5.2 LTS monolith, server-rendered with Django templates + Bootstrap 5 + vanilla JS. No SPA framework,
no Node.js, no paid services, no mandatory AI.

```
config/                 settings (base, development, demo, test, test_sqlite, production), urls, wsgi/asgi
apps/
  core/                 base models, ApplicationSettings singleton, permissions, validators, tokens, rate limiting,
                        private storage & file serving, error pages, System Administration, seed_demo
  accounts/             custom User (email login, roles + permission flags), EmployeeProfile, InterviewerExpertise,
                        login/logout/password reset/profile
  audit/                AuditLog + log_action service (also the activity history of every candidate)
  customers/            Customer, CustomerContact
  requisitions/         JobRole, JobRequisition
  evaluations/          EvaluationTemplate/Version, Competency, TemplateCompetency, InterviewFeedback, CompetencyRating,
                        FeedbackRevision; template builder; dynamic evaluation form; feedback services
  candidates/           Candidate, CandidateApplication, CandidateResume; workflow (state machine); registration services
  invitations/          CandidateInvitation, InterviewerInvitation; secure invitation engine; public candidate portal
  interviewers/         interviewer management screens (data lives in accounts)
  interviews/           InterviewRound, CandidateRound, RoundDecision, InterviewAssignment, InterviewSchedule
  assessments/          ConsolidatedAssessment, FinalRecommendation, AssessmentApproval; consolidation & approval services
  reports/              GeneratedReport, ReportDelivery, ReportAccessToken; WeasyPrint/pypdf services
  notifications/        Notification, EmailQueue, EmailDeliveryLog, ReminderRule; queue processor; reminders; commands
  analytics/            Chart.js analytics from live queries
  dashboard/            role dashboards and role-based home redirect
templates/              base layouts, components, per-portal templates, PDF and email templates
static/                 css (main/dashboard/forms/reports with CSS variables), js, images, vendor (offline libraries)
private_media/          resumes/ and reports/ – never publicly served
```

## Layers
| Layer | Where |
|---|---|
| Presentation | `templates/`, `static/`, thin views (`apps/*/views.py`), forms (`apps/*/forms.py`) |
| Business logic | `services.py` per app, `candidates/workflow.py`, `interviews/progression.py`, `assessments/consolidation.py`, `notifications/reminders.py` |
| Data | `models.py` per app + migrations |
| AuthN/AuthZ | `accounts/backends.py`, `core/permissions.py` (role decorators + object-level checks) |
| Notifications | `notifications/services.py` (queue), `email_templates.py` (subjects), `templates/emails/` |
| PDF | `reports/services.py`, `templates/reports/pdf_*.html` |
| Security utilities | `core/tokens.py`, `core/ratelimit.py`, `core/validators.py`, `core/storage.py`, `core/files.py` |

## Key design decisions
* **Candidate vs CandidateApplication** – a person can apply to many requisitions; status lives on the application.
* **Invitation placeholder** – inviting a candidate creates the Candidate + Application in `INVITED` state, so HR sees
  pending registrations in the same list; registration completes the same records (manual and invitation flows share
  `candidates.services.register_candidate`).
* **Workflow state machine** – `candidates/workflow.py` holds `ALLOWED_TRANSITIONS`; invalid transitions raise
  `InvalidTransition`; every change is audited. Hiring recommendations are stored separately (FinalRecommendation).
* **Sequential progression** uses a CandidateRound per application and configured round. The active round has an opening time and no finish time. Decisions reference the revision seen by the reviewer. A transaction locks the application before mutation, with SQLite IMMEDIATE transactions and PostgreSQL row locks. See [workflow guide](SEQUENTIAL_INTERVIEWS.md).
* **Versioned templates** – feedback references the exact `EvaluationTemplateVersion` used; published versions are
  read-only; editing creates a new draft version.
* **Approved snapshot** – approval freezes a JSON snapshot; customer PDFs render only that snapshot. Reopening invalidates
  approvals and reports and starts a new assessment version.
* **Database email queue** – every email is a row with dedupe key, retries, back-off, logs and stale-lock recovery.
  `EMAIL_QUEUE_SEND_IMMEDIATELY=True` sends after commit for responsiveness; scheduled `run_automation` processes the rest.
* **Rate limiting** uses Django's database cache table (created by a migration) so it works across WSGI workers.
