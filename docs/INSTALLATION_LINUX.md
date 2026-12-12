# Installation on Linux (Ubuntu/Debian)

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-dev postgresql postgresql-contrib \
     libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libffi-dev fonts-dejavu-core
sudo -u postgres psql -c "CREATE USER flexc_user WITH PASSWORD 'choose-a-strong-password' CREATEDB;"
sudo -u postgres psql -c "CREATE DATABASE flexc_interview OWNER flexc_user ENCODING 'UTF8';"
cd flexc_interview_intelligence
./scripts/setup_linux.sh          # creates .venv, installs requirements, creates .env if missing, migrates
nano .env                         # set DB_PASSWORD, DEMO_PASSWORD (re-run the script if the DB check failed)
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py seed_demo      # optional, development only
.venv/bin/python manage.py runserver
```
RHEL/Fedora: `dnf install python3 postgresql-server pango`. macOS: `brew install python postgresql pango`.
