#!/bin/bash
# Replaces the database by a backup. The replaced one is kept with another name.
set -euo pipefail
cd "$(dirname "$0")/.."

file=${1:?"Which file? For example: scripts/restore.sh backups/lantern-2027-01-20-030000.dump"}
now=$(date +%Y%m%d%H%M%S)
query() { docker compose exec -T postgres psql -U lantern -d postgres -v ON_ERROR_STOP=1 -qc "$1"; }

# First beside the current one, so that a bad file changes nothing.
trap 'docker compose exec -T postgres dropdb -U lantern --if-exists "lantern_new_$now"' ERR
bash scripts/restore-into.sh "$file" "lantern_new_$now"

docker compose stop web
query "ALTER DATABASE lantern RENAME TO lantern_before_$now"
query "ALTER DATABASE lantern_new_$now RENAME TO lantern"
docker compose up -d --wait web
echo "Restored. The previous database is kept as lantern_before_$now."
echo "When you no longer need it: docker compose exec postgres dropdb -U lantern lantern_before_$now"
