# Future enhancements (optional modules)

* **Calendar integrations** – Microsoft 365 / Google Calendar invites and free/busy lookups for scheduling.
* **Enterprise SSO** – Azure AD / Entra ID (OIDC) or SAML via `mozilla-django-oidc` / `django-saml2-auth`.
* **Advanced scheduling** – candidate self-scheduling slots, interviewer availability, conflict detection.
* **Local AI assistance (optional, self-hosted)** – summarising evidence drafts with a local model; must remain
  advisory and require human approval (not part of the initial release by design).
* **Automated data-retention purge** – anonymise closed candidates after the approved retention period.
* **Customer portal** – authenticated customer accounts to view delivered reports instead of email.
* **Background worker** – Celery/RQ with Redis if email volume grows beyond the scheduler approach.
* **Two-factor authentication** for HR/admin users (`django-otp`).
* **Bulk import** of candidates from CSV/Excel and bulk invitations.
* **i18n** – translations of the candidate portal and emails.
* **Report designer** – per-customer report branding and section toggles.
* **Webhooks/API** – REST endpoints (Django REST Framework) for integration with an ATS/HRMS.
