# Development guide – where to change what

| To change… | Edit |
|---|---|
| Branding & colours | `static/css/main.css` (`:root` CSS variables), logo `static/images/flexc-logo.png`, PDF styles `templates/reports/_pdf_styles.html`, email header `templates/emails/_base.html` |
| Navigation | `templates/components/sidebar.html`, top bar in `templates/base.html` |
| Candidate registration fields | `apps/invitations/forms.py` (`CandidateRegistrationForm`), `apps/candidates/forms.py` (`ManualRegistrationForm`), model `apps/candidates/models.py`, field list `apps/candidates/services.py` (`CANDIDATE_FIELDS`), templates `candidate/register.html`, `hr/manual_registration.html` |
| Interviewer profile fields | `apps/accounts/models.py` (`EmployeeProfile`), `apps/accounts/forms.py`, `apps/interviewers/forms.py` |
| Database models | `apps/<app>/models.py` → `python manage.py makemigrations` → `migrate` |
| Evaluation competencies | UI: Evaluation templates → builder (no code). Initial matrices: `apps/evaluations/template_services.py` |
| Rating calculations | `apps/assessments/consolidation.py` (+ thresholds in Automation settings) |
| Evidence/validation rules | `apps/evaluations/services.py` (`MIN_TEXT_LENGTH`, `EVIDENCE_REQUIRED_FOR`) |
| Email templates | subjects `apps/notifications/email_templates.py`; bodies `templates/emails/*.html|txt` |
| Reminder rules | Automation settings screen (`ReminderRule`); logic `apps/notifications/reminders.py` |
| PDF report templates | `templates/reports/pdf_customer.html`, `pdf_internal.html` |
| User permissions | `apps/core/permissions.py`; per-user flags in System Administration; matrix `apps/core/views.py` (`ROLE_MATRIX`) |
| Workflow statuses | `apps/candidates/models.py` (`Status`) and `apps/candidates/workflow.py` (`ALLOWED_TRANSITIONS`, `MANUAL_STATUSES`) |
| Status badge colours | `apps/core/templatetags/flexc.py` (`STATUS_COLOURS`) |

## Conventions
* Business logic in `services.py`; views stay thin. Use `transaction.atomic` for multi-step changes.
* Every state change calls `audit.services.log_action` (pass `application=` to show it in the candidate activity tab).
* Permissions: decorate views with a role decorator and add object checks with `core.permissions.require(...)`.
* Forms inherit `core.forms.BSForm` / `BSModelForm` for Bootstrap styling and error highlighting.
* URL names are namespaced (`app:name`); templates use `{% url %}` only.
* Never store raw tokens; use `core.tokens.generate_token()` and store the hash.

## Common commands
```bash
python manage.py runserver
python manage.py makemigrations && python manage.py migrate
python manage.py test tests --settings=config.settings.test
python manage.py seed_demo
python manage.py run_automation
python manage.py shell
```
## Adding a new job role
Job role + template are data: create the job role in Django admin (or reuse), create a template in **Evaluation
templates**, add competencies in the builder, publish, then select it on requisitions. No code change needed.
