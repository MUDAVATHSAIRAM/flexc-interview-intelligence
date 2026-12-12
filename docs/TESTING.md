# Testing

## Automated tests (PostgreSQL)
```bash
python manage.py test tests --settings=config.settings.test --noinput
```
`config/settings/test.py` uses the same PostgreSQL server (Django creates and destroys `test_flexc_interview`), the
in-memory email backend, a temporary private-media folder and a fast password hasher.

## SQLite and sequential interview testing

Run `.\.venv\Scripts\python.exe manage.py test tests --settings=config.settings.test_sqlite` to use the isolated SQLite suite. See [sequential interviews](SEQUENTIAL_INTERVIEWS.md) for local demo setup and review instructions.

| File | Tests | Covers |
|---|---|---|
| test_progression.py | 20 | round setup, sequencing, roles, automatic interview completion, pre-start drafts, panel feedback, duplicate and concurrent decisions, rollback, revisions, rejection, PDFs, dashboard rendering and idempotent seeding |
| test_round_migration.py | 1 | populated historical upgrade, ambiguous records, preserved passwords, feedback, approvals and reports |
| test_authentication.py | 9 | HR/interviewer/panel login + role redirect, invalid password, inactive user, login rate limiting, generic forgot-password response, POST-only logout, password strength |
| test_permissions.py | 8 | anonymous redirect, interviewer blocked from HR screens, HR blocked from admin, object-level assigned-only access, panel-lead scoping, private resume access, CSV export permission |
| test_invitations.py | 11 | candidate invitation + email, hash-only storage + redaction, GET does not consume token, expiry, revocation, resend invalidation, single-use, invalid token, already-registered guard, interviewer invitation/activation, domain restriction |
| test_candidate_registration.py | 8 | manual registration, shared models for both flows, identity tampering blocked, duplicate detection, resume validation (type, fake, corrupted), password-protected PDF, size limit, experience validation |
| test_interviewer_management.py | 6 | deactivation (history kept, login blocked), inactive cannot be assigned, reactivation, expertise edit, resend invitation, workload screens |
| test_assignments.py | 7 | multi-interviewer assignment + notification, duplicate prevention, scheduling, reschedule/cancel, unregistered guard, reassignment, recommendations |
| test_evaluation.py | 10 | draft saving, mandatory evidence, evidence for extreme ratings, mandatory not N/A, submission locking, unauthorised access, duplicate feedback, authorised reopen with revision, interviewer cannot reopen, N/A stored as NULL |
| test_consolidation.py | 6 | N/A exclusion, averages + configurable disagreement, normalised weighting, insufficient coverage / no division by zero, drafts excluded, ready-for-approval transition |
| test_approval.py | 8 | approval only when complete, approval permission, panel-lead scope, justification + confirmation, approved cannot be silently modified, reopen invalidates, invalid transitions, activity history |
| test_reports.py | 13 | reports require approval, customer confidentiality, internal content, snapshot-only rendering, corrupted resume merge, PDF merge, real PDF generation + resume append, versioning, invalidation blocks delivery, delivery authorisation + email attachment, unauthorised recipient, secure link limits, internal report not deliverable |
| test_notifications.py | 9 | queue processing + logs, duplicate prevention, retry/fail with scrubbed error, stale job recovery, feedback reminder idempotency, interview reminder, registration reminder rotation, management commands, HR notifications |

## Manual end-to-end checklist (acceptance criteria)
Use two browsers (or a private window) for HR and interviewer.
1. Start the isolated demo described in the workflow guide and open http://127.0.0.1:8000.
2. Sign in as HR (`hr@flexc.example` after `seed_demo`, or your superuser).
3. Customers → Add customer; Job requisitions → Create requisition (Agentic AI Engineer template, two rounds).
4. Interviewers → Invite interviewer (your test email).
5. Copy the activation link from the terminal (or on-screen dev message) → activate in a private window.
6. Candidates → Add candidate → Invite through email.
7. Open the registration link from the terminal output.
8. Submit details + a PDF resume → see the reference number.
9. Open the same link again → "already been used".
10. Add candidate → Manual registration for a second candidate.
11. Candidate profile → Assign interviewers → select two (the new one + a demo interviewer).
12. Schedule interview (video, meeting link) → notifications appear in the terminal.
13. Sign in as the interviewer.
14. Assigned candidates shows only the assigned candidate.
15. Start evaluation – rate competencies, use N/A on an optional one.
16. Save draft; reopen and continue.
17. After the scheduled start, finish the interview early and submit valid feedback without HR intervention. Verify the interview is completed, the submission is locked and the round waits for the other interviewer.
18. Re-open the evaluation URL → redirected to read-only view (locked). Repeat 13–17 for the second interviewer.
19. As an authorized reviewer, open Round Approvals. Check averages, disagreements and evidence. Approve the first round and verify Round 2 becomes ready. Repeat assignment through feedback and approve the final round before opening the consolidated assessment.
20. Final approval → enter values, recommendation, justification, confirm.
21. Reports → Generate internal PDF.
22. Generate customer PDF (append resume ticked).
23. Confirm the last pages of the customer PDF are the original resume.
24. Preview / download both PDFs; confirm the customer PDF has no internal comments.
25. Deliver to customer → choose contact, attachment or secure link, confirm → email printed in terminal; status *Report delivered*.
26. Notifications (bell) and Audit history show every step.
Extra: Feedback tracking → Remind / Reassign / Request correction; Automation settings; `python manage.py run_automation --settings=config.settings.demo`.
