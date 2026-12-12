# Email configuration

All emails go through the database-backed queue (`notifications.EmailQueue`) with HTML + plain-text bodies,
duplicate prevention (`dedupe_key`), retries with exponential back-off, per-attempt logs and redaction of one-time links
after processing.

## Local development (default)
```
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
```
Emails print in the `runserver` terminal – copy the candidate registration or activation link from there.
With `SHOW_DEV_LINKS=True` (development default) the link is also shown on screen after sending.

## Mailpit (optional local inbox)
```bash
docker run -d -p 8025:8025 -p 1025:1025 axllent/mailpit      # or the Windows binary from mailpit.axllent.org
```
```
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=127.0.0.1
EMAIL_PORT=1025
EMAIL_USE_TLS=False
DEFAULT_FROM_EMAIL=FlexC Interview Intelligence <no-reply@flexc.local>
```
Open http://localhost:8025.

## Production SMTP (e.g. Microsoft 365 / company relay)
```
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.office365.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=recruitment@flexc.example
EMAIL_HOST_PASSWORD=<app password – environment only>
DEFAULT_FROM_EMAIL=FlexC Recruitment <recruitment@flexc.example>
```
Credentials live only in environment variables; the Email Configuration screen shows whether they are set, never their values.
Do not hard-code Gmail passwords or company credentials anywhere.

## Testing
System administrators: **Email configuration → Send test email**. Logs: **Email logs** (retry failed jobs; jobs that
contained one-time links cannot be retried – resend the invitation instead).

## Sending mode
`EMAIL_QUEUE_SEND_IMMEDIATELY=True` sends each job right after its transaction commits; failures are retried by
`python manage.py process_email_queue` (part of `run_automation`). Set it to `False` to send only from the scheduler.

## Templates
Subjects: `apps/notifications/email_templates.py`. Bodies: `templates/emails/<key>.html` and `.txt`
(candidate invitation/confirmation/reminder/expiry, interviewer invitation/activation, assignment, schedule
confirmation/reschedule/cancel/reminder, feedback reminder/submitted, assessment ready/approved, customer report,
registration completed (HR), correction requested, password reset, test email).
