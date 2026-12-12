# Security and privacy

| Requirement | Implementation |
|---|---|
| Password hashing | Django PBKDF2 (default hasher); strength validator (`core.validators.PasswordStrengthValidator`, min 10 chars, upper/lower/digit/symbol) |
| CSRF | `CsrfViewMiddleware` on every form; branded CSRF failure page |
| Sessions | HttpOnly cookies; "remember me" off → browser-session only; 8-hour max; secure cookies + HSTS in production |
| Role-based permissions | `core.permissions` decorators (`hr_required`, `admin_required`, `review_required`, `interviewer_required`) |
| Object-level authorisation | interviewers only see/evaluate their active assignments; panel leads only their panels (`can_view_application`, `can_review_application`) |
| Fine-grained flags | `can_approve_assessments`, `can_manage_templates`, `can_authorize_delivery` per user |
| Input validation | Django forms, model validators, server-side evaluation validation |
| SQL injection | ORM only; no raw SQL |
| XSS | template auto-escaping; user text rendered escaped; CSV export protected from formula injection |
| File uploads | PDF only; size limit (`MAX_RESUME_SIZE_MB`); `%PDF-` magic check; parsed by pypdf; encrypted/corrupted rejected; random UUID file names; SHA-256 stored |
| Private media | `PRIVATE_MEDIA_ROOT` outside `static`; `MEDIA_URL=None`; `PrivateStorage.url()` raises; files streamed by authorised views with `Cache-Control: private, no-store` and `nosniff` |
| Invitation tokens | `secrets.token_urlsafe(32)`; only SHA-256 hash stored; single-use; consumed only on successful POST in a `select_for_update` transaction; expiry; revocation; resend invalidates; emails containing one-time links are redacted from the queue after processing; tokens never logged |
| Rate limiting | login (per IP+email, 5/15 min), password reset (per IP), token validation (per IP), invitation sending (per HR user) – DB cache, works across workers |
| Audit logging | `audit.AuditLog` append-only (read-only in admin); logins, failures, every workflow change, approvals, reports, downloads, deliveries, settings changes |
| Secrets | environment variables only (`.env`, never committed); SMTP password never displayed |
| HTTPS | production settings: `SECURE_SSL_REDIRECT`, HSTS (1 year), secure cookies, proxy SSL header, `X-Frame-Options: DENY` |
| Allowed hosts | `DJANGO_ALLOWED_HOSTS` required in production |
| Customer report access | only VALID customer reports of the current approved assessment; recipients limited to the customer's authorised contacts; secure links expire, have a download limit and can be revoked |
| Confidentiality | internal comments, HR notes, individual feedback and approver justification never appear in customer reports (automated tests) |
| Human decision | the system never recommends hire/reject; final recommendation requires an authorised approver + explicit confirmation |

## Data retention & deletion (proposed – requires FlexC approval)
* `ApplicationSettings.data_retention_days` (default 730) documents the retention period for closed candidates.
* Recommended process: monthly, HR reviews candidates *Closed/Withdrawn* longer than the retention period; an
  administrator anonymises personal fields and deletes resume files via Django admin, keeping assessment statistics.
  (Automated purge is listed in FUTURE_ENHANCEMENTS because it needs FlexC policy sign-off.)
* Candidates may request access/deletion through HR (privacy notice placeholder in System Administration).

## Backups
Daily `scripts/backup_database.*` (database + private files), stored encrypted off-server, restore tested quarterly.

## Demo data
`seed_demo` creates fictional people with `.example` domains only and refuses to run when `DEBUG=False`.

## Hardening checklist
`python manage.py check --deploy` (the only remaining notice is the optional HSTS preload flag), run behind HTTPS,
restrict PostgreSQL to localhost, run the service under a non-admin account, keep OS/Python packages patched,
restrict file-system permissions on `private_media` and `.env`.
