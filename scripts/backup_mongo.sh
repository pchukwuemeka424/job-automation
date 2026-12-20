#!/usr/bin/env bash
set -euo pipefail

# Backup MongoDB to ./backups with timestamp
TIMESTAMP=$(date -u +"%Y%m%dT%H%M%SZ")
OUT_DIR="${BACKUP_DIR:-./backups}"
mkdir -p "$OUT_DIR"

URI="${MONGODB_URI:-mongodb://localhost:27017}"
DB="${MONGODB_DATABASE:-careeros}"

echo "Backing up $DB from $URI → $OUT_DIR/careeros_$TIMESTAMP"
mongodump --uri="$URI" --db="$DB" --out="$OUT_DIR/careeros_$TIMESTAMP"
echo "Done."
