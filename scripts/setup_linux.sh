#!/usr/bin/env bash
# One-time setup on Linux/macOS. Never overwrites .env or drops databases.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
command -v "$PY" >/dev/null || { echo "python3 not found"; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' || { echo "Python 3.10+ required"; exit 1; }
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/pip install --upgrade pip >/dev/null
.venv/bin/pip install -r requirements.txt
if [ ! -f .env ]; then
  cp .env.example .env
  SECRET=$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(50))')
  sed -i.bak "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=${SECRET}|" .env && rm -f .env.bak
  echo ".env created – set DB_PASSWORD before continuing if needed."
else
  echo ".env exists – unchanged."
fi
if ! .venv/bin/python - <<'PY'
import os, sys
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
import django; django.setup()
from django.db import connection
try:
    connection.ensure_connection(); print("PostgreSQL connection OK")
except Exception as exc:
    print("Database connection failed:", exc); sys.exit(2)
PY
then echo "Fix the database settings (docs/DATABASE_SETUP.md) and re-run."; exit 2; fi
.venv/bin/python manage.py migrate
.venv/bin/python manage.py load_initial_templates
.venv/bin/python manage.py check
echo "Done. Next: .venv/bin/python manage.py createsuperuser && .venv/bin/python manage.py runserver"
