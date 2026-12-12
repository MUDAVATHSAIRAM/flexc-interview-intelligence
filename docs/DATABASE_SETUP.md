# Database setup (PostgreSQL)

PostgreSQL is the primary and only production-supported database.

## Create user and database
```sql
CREATE USER flexc_user WITH PASSWORD 'choose-a-strong-password' CREATEDB;
CREATE DATABASE flexc_interview OWNER flexc_user ENCODING 'UTF8';
```
`CREATEDB` is only needed to run the automated tests (Django creates `test_flexc_interview`). In production you can
revoke it: `ALTER USER flexc_user NOCREATEDB;`

## Configure `.env`
```
DB_ENGINE=postgresql
DB_NAME=flexc_interview
DB_USER=flexc_user
DB_PASSWORD=choose-a-strong-password
DB_HOST=127.0.0.1
DB_PORT=5432
```

## Migrations
```bash
python manage.py migrate                 # creates all tables (and the cache table used for rate limiting)
python manage.py load_initial_templates  # three initial job roles + evaluation templates (idempotent)
python manage.py showmigrations          # verify
```
After changing a model: `python manage.py makemigrations <app>` then `migrate`. Never edit applied migrations.

## Useful checks
```bash
psql -h 127.0.0.1 -U flexc_user -d flexc_interview -c "\dt"
python manage.py dbshell
```

## Backups and restore
See `scripts/backup_database.ps1` / `scripts/backup_database.sh` (pg_dump custom format + private files).
```bash
pg_restore -h 127.0.0.1 -U flexc_user -d flexc_interview --clean --if-exists backups/<stamp>/database.dump
```
Schedule daily backups and copy them off-server. Resumes and reports live in `private_media/` and must be backed up together
with the database because the database stores only their metadata.

## Data model
See [DATABASE_ERD.md](DATABASE_ERD.md).
