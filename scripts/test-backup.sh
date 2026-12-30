#!/bin/bash
# Restores a backup beside the real database, checks it and throws the copy away.
# A backup that was never restored is only a hope.
set -euo pipefail
cd "$(dirname "$0")/.."

file=${1:-$(ls backups/lantern-*.dump | tail -n 1)}
copy="lantern_test_$(date +%s)"
trap 'docker compose exec -T postgres dropdb -U lantern --if-exists "$copy"' EXIT
echo "Restoring $file"
bash scripts/restore-into.sh "$file" "$copy"
echo "This backup can be restored."
