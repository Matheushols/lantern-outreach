#!/bin/bash
# Used by the other scripts: creates a database from a backup and checks what is in it.
set -euo pipefail
cd "$(dirname "$0")/.."
file=$1 database=$2

docker compose exec -T postgres createdb -U lantern "$database"
docker compose exec -T postgres pg_restore -U lantern --exit-on-error --single-transaction \
  --dbname="$database" < "$file"
docker compose run --rm --no-deps -T web sh -c \
  "DATABASE_URL=\${DATABASE_URL%/*}/$database python manage.py check_data"
