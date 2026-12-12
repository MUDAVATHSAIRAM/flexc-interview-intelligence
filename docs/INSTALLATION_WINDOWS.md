# Installation on Windows (Visual Studio Code)

## 1. Install the required software
| Software | Version | Notes |
|---|---|---|
| Python | 3.12 (3.10–3.13 supported) | python.org installer – tick **Add python.exe to PATH** |
| PostgreSQL | 14 or newer (16/17 recommended) | EDB installer; remember the `postgres` password; include *Command Line Tools* |
| GTK3 runtime / Pango | latest | Needed by WeasyPrint for PDFs – see [PDF_CONFIGURATION.md](PDF_CONFIGURATION.md) |
| Visual Studio Code | latest | Install the recommended extensions when prompted (`.vscode/extensions.json`) |
| Git (optional) | latest | |

## 2. Create the database
Open **SQL Shell (psql)** or pgAdmin and run (choose your own password):
```sql
CREATE USER flexc_user WITH PASSWORD 'choose-a-strong-password' CREATEDB;
CREATE DATABASE flexc_interview OWNER flexc_user ENCODING 'UTF8';
```
`CREATEDB` lets the automated tests create their temporary test database.

## 3. Run the setup script
Open the project folder in VS Code → *Terminal → New Terminal* (PowerShell):
```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
```
The script checks Python, creates `.venv`, installs `requirements.txt`, creates `.env` from `.env.example`
(only if missing – it never overwrites), checks the PostgreSQL connection and runs migrations.
If the database check fails, edit `.env` (`DB_PASSWORD=...`) and run the script again.

### Manual alternative
```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env          # then edit DJANGO_SECRET_KEY, DB_PASSWORD, DEMO_PASSWORD
python -c "import secrets; print(secrets.token_urlsafe(50))"   # paste into DJANGO_SECRET_KEY
python manage.py migrate
python manage.py load_initial_templates
```

## 4. First administrator and demo data
```powershell
.venv\Scripts\python manage.py createsuperuser        # email + password; becomes System Administrator
.venv\Scripts\python manage.py seed_demo              # optional fictional demo data (development only)
```
Set `DEMO_PASSWORD` in `.env` before `seed_demo` to choose the demo password; otherwise a random one is printed once.

## 5. Run
```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_windows.ps1
```
or press **F5** in VS Code and choose **Django: runserver**. Open http://127.0.0.1:8000.
Emails (invitations, notifications) are printed in the terminal by the console email backend. In
development the one-time invitation link is also shown on screen after sending (`SHOW_DEV_LINKS`).

## 6. Select the interpreter in VS Code
`Ctrl+Shift+P` → *Python: Select Interpreter* → `.venv\Scripts\python.exe`. `.vscode/settings.json` already points there.

## 7. Optional: SQLite quick demo
For a UI-only demonstration without PostgreSQL set `DB_ENGINE=sqlite` in `.env` and run `migrate`. PostgreSQL remains the
supported database; the automated tests and production require PostgreSQL.
