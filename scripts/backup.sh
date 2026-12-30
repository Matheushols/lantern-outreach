#!/bin/bash
# Saves the whole database in one file. The keys are NOT in it: keep them in another place.
set -euo pipefail
cd "$(dirname "$0")/.."

umask 077
mkdir -p backups
file="backups/lantern-$(date +%Y-%m-%d-%H%M%S).dump"
trap 'rm -f "$file.part"' EXIT
docker compose exec -T postgres pg_dump -U lantern --format=custom lantern > "$file.part"
mv "$file.part" "$file" # a file with the final name is always complete
echo "$file"
