#!/usr/bin/env bash
# Back up PostgreSQL + private files into ./backups/<timestamp>/ (never deletes old backups).
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
STAMP=$(date +%Y%m%d_%H%M%S)
DEST="backups/$STAMP"; mkdir -p "$DEST"
PGPASSWORD="${DB_PASSWORD}" pg_dump -h "${DB_HOST:-127.0.0.1}" -p "${DB_PORT:-5432}" -U "${DB_USER}" -F c \
  -f "$DEST/database.dump" "${DB_NAME}"
tar -czf "$DEST/private_media.tar.gz" -C "${PRIVATE_MEDIA_ROOT:-private_media}" .
chmod 600 "$DEST"/*
echo "Backup written to $DEST"
