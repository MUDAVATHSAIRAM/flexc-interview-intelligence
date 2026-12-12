# Deployment on the FlexC server

## Checklist
1. Install Python 3.12, PostgreSQL, WeasyPrint native libs (see PDF_CONFIGURATION.md).
2. Copy the project (no `.venv`, no `.env` from development) to e.g. `C:\apps\flexc_interview_intelligence` or
   `/opt/flexc_interview_intelligence`; run the setup script.
3. Production `.env`:
```
DJANGO_SETTINGS_MODULE=config.settings.production
DJANGO_SECRET_KEY=<50+ random chars>
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=interviews.flexc.example
DJANGO_CSRF_TRUSTED_ORIGINS=https://interviews.flexc.example
APP_BASE_URL=https://interviews.flexc.example
DB_PASSWORD=<strong password>
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
... SMTP settings ...
PRIVATE_MEDIA_ROOT=D:\flexc_private_media      # outside the web root, backed up
ALLOWED_EMPLOYEE_EMAIL_DOMAINS=flexc.example
```
   Production settings refuse to start without a strong secret key, PostgreSQL and a DB password; they enable
   HTTPS redirect, HSTS, secure cookies and `X-Frame-Options: DENY`, and force `SHOW_DEV_LINKS=False`.
4. `python manage.py migrate`, `python manage.py load_initial_templates`, `python manage.py collectstatic --noinput`,
   `python manage.py createsuperuser`, `python manage.py check --deploy`.
5. **Never** run `seed_demo` in production (it refuses when `DEBUG=False`).
6. Schedule automation and backups (AUTOMATION_SETUP.md).

## Windows Server (IIS + Waitress)
* Run Waitress as a service (e.g. with NSSM): `nssm install FlexCInterview "C:\apps\flexc_interview_intelligence\.venv\Scripts\waitress-serve.exe" --listen=127.0.0.1:8001 --threads=8 config.wsgi:application`
  with *Startup directory* the project folder and environment `DJANGO_SETTINGS_MODULE=config.settings.production`.
* IIS: install **URL Rewrite** + **ARR**, enable proxy, add an HTTPS binding with the FlexC certificate and a reverse-proxy
  rule to `http://127.0.0.1:8001`, set server variable `HTTP_X_FORWARDED_PROTO=https`.
* Serve `/static/` from `staticfiles\` via an IIS virtual directory. **Do not** expose `private_media`.

## Linux (nginx + gunicorn + systemd)
```ini
# /etc/systemd/system/flexc.service
[Unit]
Description=FlexC Interview Intelligence
After=network.target postgresql.service
[Service]
User=flexc
WorkingDirectory=/opt/flexc_interview_intelligence
EnvironmentFile=/opt/flexc_interview_intelligence/.env
ExecStart=/opt/flexc_interview_intelligence/.venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8001 --workers 3 --timeout 120
Restart=always
[Install]
WantedBy=multi-user.target
```
```nginx
server {
    listen 443 ssl http2;
    server_name interviews.flexc.example;
    ssl_certificate     /etc/ssl/flexc/fullchain.pem;
    ssl_certificate_key /etc/ssl/flexc/privkey.pem;
    client_max_body_size 12m;
    location /static/ { alias /opt/flexc_interview_intelligence/staticfiles/; expires 7d; }
    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
    }
}
server { listen 80; server_name interviews.flexc.example; return 301 https://$host$request_uri; }
```
`private_media/` must never be mapped to a URL; files are streamed by authorised Django views only.

## Updating
Back up → pull new code → `pip install -r requirements.txt` → `migrate` → `collectstatic` → restart the service.
