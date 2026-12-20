#!/usr/bin/env bash
# Puts a backup back:  deploy/restore.sh backups/leads-2027-01-31.sql.gz
# This replaces everything that is in that database now.
set -euo pipefail
cd "$(dirname "$0")/.."
file=${1:?name the backup file}
[ -f "$file" ] || { echo "No such file: $file"; exit 1; }
name=$(basename "$file" | cut -d- -f1)
case $name in leads|n8n) ;; *) echo "The file name must start with leads- or n8n-"; exit 1;; esac
gunzip -t "$file"
docker compose stop n8n n8n-worker
gunzip -c "$file" | docker compose exec -T db psql -qU postgres -v ON_ERROR_STOP=1 --single-transaction "$name" >/dev/null
docker compose start n8n n8n-worker
echo "Restored $name from $file"
