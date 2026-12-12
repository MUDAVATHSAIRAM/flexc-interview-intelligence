#!/usr/bin/env bash
# Cron entry example (every 10 minutes):
# */10 * * * * /opt/flexc_interview_intelligence/scripts/run_automation.sh >> /var/log/flexc_automation.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
export DJANGO_SETTINGS_MODULE=${DJANGO_SETTINGS_MODULE:-config.settings.production}
.venv/bin/python manage.py run_automation
