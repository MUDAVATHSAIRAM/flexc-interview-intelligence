# Troubleshooting

| Symptom | Fix |
|---|---|
| `psql`/`connection refused` | Start PostgreSQL service (`services.msc` → postgresql-x64-NN); check `DB_HOST/DB_PORT` |
| `password authentication failed for user "flexc_user"` | Fix `DB_PASSWORD` in `.env` or reset: `ALTER USER flexc_user WITH PASSWORD '...';` |
| `permission denied to create database` when running tests | `ALTER USER flexc_user CREATEDB;` |
| `ImproperlyConfigured: A strong DJANGO_SECRET_KEY…` | Production settings need a 40+ char key; development uses `config.settings.development` |
| `relation "flexc_cache" does not exist` | `python manage.py migrate` (creates it) or `python manage.py createcachetable` |
| `OSError: cannot load library 'libgobject-2.0-0'` / PDF buttons disabled | Install WeasyPrint native libraries (PDF_CONFIGURATION.md) and restart the terminal |
| PowerShell: "running scripts is disabled" | Use `powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1` |
| Activate venv fails in VS Code | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` or select the interpreter `.venv\Scripts\python.exe` |
| No invitation email visible | Console backend prints in the runserver terminal; in development the link is also flashed on screen. Check **Email logs** |
| Invitation link says invalid | It was used, expired, revoked or replaced by a resend (only the newest link works) |
| "Too many sign-in attempts" | Wait 15 minutes (or clear the cache: `python manage.py shell -c "from django.core.cache import cache; cache.clear()"`) |
| Upload rejected | PDF only, not password-protected, not corrupted, under `MAX_RESUME_SIZE_MB` |
| Requisition form shows no templates | Run `python manage.py load_initial_templates` or publish a template version |
| Cannot approve | Needs all assigned feedback submitted and a user with approval permission (panel leads: only own panels) |
| Report cannot be delivered | Only VALID customer reports from the current approved assessment, to authorised contacts, by users with delivery permission |
| Static files missing in production | `python manage.py collectstatic` and serve `staticfiles/` from IIS/nginx |
| Times look wrong | `TIME_ZONE` in `.env` (default Asia/Kolkata); interview schedules store their own time zone |
