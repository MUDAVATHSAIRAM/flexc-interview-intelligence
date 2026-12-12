# Sequential interview implementation

See the [Windows setup, migration guidance and walkthrough](SEQUENTIAL_INTERVIEWS.md) and [test matrix](TESTING.md). The demo uses separate SQLite settings. The configured PostgreSQL database and .env were left unchanged. No packages were installed.

## Screens and access

| Screen | Access and changes |
| --- | --- |
| Requisitions | HR configures the ordered rounds on create or edit. Details show the process. First registration locks the configuration. |
| Candidates | HR can register or invite. HR and the assigned Panel Lead can inspect progress on the candidate detail page. Interviewers use My Interviews for their own assignments and private resume access. |
| Calendar and Feedback Tracking | HR assigns and schedules the active round, manages replacements and reminders, and follows submission status by panel. |
| Interviewer workspace | The first valid submission at or after the start completes the interview. The round waits for all assigned evaluations before review. Interviewers can save drafts and respond to authorized requests for revisions. |
| Round Approvals at `/interviews/approvals/` | New filtered review list for approval-enabled HR and Panel Leads. Leads are scoped to their applications. |
| Round review at `/interviews/approvals/<stage-id>/` | New evidence and decision view. Decisions require a CSRF-protected POST, current revision, configured role, review permission and justification. A round interviewer cannot decide that round. Administrators act as HR. Rejection requires confirmation. |
| Consolidated assessment and reports | A terminal interview decision enables assessment preparation. Final approval is separate. Internal and customer reports use separate fields. Authorized HR or an administrator confirms delivery. |
| Dashboards, analytics, notifications and audit history | Role-specific queues, reached-round rates, feedback and outcome tracking, deduplicated notices and recorded decisions. |

## Schema and migration notes

- `candidates.0003` adds CandidateApplication.interview_status while retaining the original lifecycle status.
- `evaluations.0003` extends InterviewFeedback with practical and communication observations and stage-specific recommendation choices. FeedbackRevision stores earlier submissions.
- `interviews.0002` extends InterviewRound with configuration and a pinned template version. CandidateRound holds per-application progress. RoundDecision records the reviewer, transition, justification and optional customer summary per revision. Constraints protect sequence, stage and decision uniqueness.
- `interviews.0003` initializes clear first-round work and flags ambiguous histories for review. It does not infer approvals. A flagged application needs authorized reconciliation before new work can continue.

## Verification on Windows

- All 116 tests passed on SQLite after the automatic completion update. The earlier 113-test suite passed on a separate temporary PostgreSQL 19 cluster. PostgreSQL verification of the latest changes remains outstanding. Tests included a populated historical upgrade, concurrent decisions, real WeasyPrint rendering, resume inclusion and customer confidentiality.
- Django system checks reported no issues. The migration consistency check detected no changes.
- The demo was migrated and seeded twice. The second run added no records or mail jobs. The HR sign-in and six scenario pages were checked with the Django client. The running login page returned HTTP 200.
- Headless Chrome checked rendered pages at 390 and 1366 pixels. The requisition form generated the right sequence and total as the count changed from four to two to five. The form, approval list, review page and six candidate profiles fit both widths after the mobile profile fix. This check did not submit live decisions. No production deployment or external mail delivery was performed.

## Generated local data

`db.sqlite3` and 16 fictional resume PDFs under `private_media/sqlite_demo/resumes/` are local demo data. The source inventory below excludes these, caches, logs and temporary test output.

## Modified files (74)

- `.gitignore`
- `README.md`
- `apps/analytics/views.py`
- `apps/assessments/admin.py`
- `apps/assessments/consolidation.py`
- `apps/assessments/services.py`
- `apps/assessments/views.py`
- `apps/candidates/admin.py`
- `apps/candidates/forms.py`
- `apps/candidates/models.py`
- `apps/candidates/services.py`
- `apps/candidates/views.py`
- `apps/candidates/workflow.py`
- `apps/core/admin.py`
- `apps/core/management/commands/seed_demo.py`
- `apps/core/templatetags/flexc.py`
- `apps/dashboard/views.py`
- `apps/evaluations/admin.py`
- `apps/evaluations/forms.py`
- `apps/evaluations/models.py`
- `apps/evaluations/services.py`
- `apps/evaluations/views.py`
- `apps/interviews/admin.py`
- `apps/interviews/forms.py`
- `apps/interviews/models.py`
- `apps/interviews/services.py`
- `apps/interviews/urls.py`
- `apps/interviews/views.py`
- `apps/invitations/views.py`
- `apps/notifications/email_templates.py`
- `apps/notifications/reminders.py`
- `apps/notifications/services.py`
- `apps/notifications/views.py`
- `apps/reports/admin.py`
- `apps/reports/services.py`
- `apps/reports/views.py`
- `apps/requisitions/admin.py`
- `apps/requisitions/forms.py`
- `apps/requisitions/views.py`
- `config/settings/base.py`
- `docs/DATABASE_ERD.md`
- `docs/PROJECT_ARCHITECTURE.md`
- `docs/SCREEN_FLOW.md`
- `docs/TESTING.md`
- `docs/USER_GUIDE_HR.md`
- `docs/USER_GUIDE_INTERVIEWER.md`
- `static/css/main.css`
- `templates/components/sidebar.html`
- `templates/hr/analytics.html`
- `templates/hr/calendar.html`
- `templates/hr/candidate_list.html`
- `templates/hr/candidate_profile.html`
- `templates/hr/consolidated_assessment.html`
- `templates/hr/dashboard.html`
- `templates/hr/edit_schedule.html`
- `templates/hr/feedback_tracking.html`
- `templates/hr/final_approval.html`
- `templates/hr/requisition_detail.html`
- `templates/hr/requisition_form.html`
- `templates/interviewer/assigned_list.html`
- `templates/interviewer/assigned_profile.html`
- `templates/interviewer/dashboard.html`
- `templates/interviewer/evaluation_form.html`
- `templates/interviewer/feedback_detail.html`
- `templates/interviewer/feedback_submitted.html`
- `templates/panel/dashboard.html`
- `templates/reports/pdf_customer.html`
- `templates/reports/pdf_internal.html`
- `tests/helpers.py`
- `tests/test_approval.py`
- `tests/test_candidate_registration.py`
- `tests/test_consolidation.py`
- `tests/test_evaluation.py`
- `tests/test_notifications.py`

## New files (18)

- `apps/candidates/migrations/0003_sequential_rounds.py`
- `apps/evaluations/migrations/0003_sequential_rounds.py`
- `apps/interviews/migrations/0002_sequential_rounds.py`
- `apps/interviews/migrations/0003_preserve_history.py`
- `apps/interviews/progression.py`
- `config/settings/demo.py`
- `config/settings/test_sqlite.py`
- `docs/SEQUENTIAL_CHANGES.md`
- `docs/SEQUENTIAL_INTERVIEWS.md`
- `templates/emails/round_update.html`
- `templates/emails/round_update.txt`
- `templates/hr/_process.html`
- `templates/hr/_timeline.html`
- `templates/hr/round_approvals.html`
- `templates/hr/round_review.html`
- `templates/reports/_rounds.html`
- `tests/test_progression.py`
- `tests/test_round_migration.py`
