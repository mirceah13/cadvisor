#!/usr/bin/env bash
# Back up the database and every stored file of a running CADVisor stack.
#
#   scripts/backup.sh [destination folder]        default: backups/
#
# Writes backups/<UTC time>/ holding database.dump (pg_dump custom format),
# storage.tar (every object in file storage) and SHA256SUMS. Reads only.
#
# The containers are found by name; set them for another stack, e.g. the
# production-like one:  DB_CONTAINER=cadvisor-prod-postgres API_CONTAINER=cadvisor-prod-api
set -euo pipefail

DB_CONTAINER="${DB_CONTAINER:-cadvisor-postgres}"
API_CONTAINER="${API_CONTAINER:-cadvisor-api}"
dest="${1:-backups}/$(date -u +%Y%m%dT%H%M%SZ)"

mkdir -p "$dest"
chmod 700 "$dest"       # a backup holds everything the product knows: keep it to its owner

echo "Database -> $dest/database.dump"
docker exec "$DB_CONTAINER" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner' \
  > "$dest/database.dump"

echo "Stored files -> $dest/storage.tar"
docker exec -w /app -e PYTHONPATH=/app "$API_CONTAINER" python scripts/storage_backup.py export > "$dest/storage.tar"

(cd "$dest" && shasum -a 256 database.dump storage.tar > SHA256SUMS)
docker exec "$DB_CONTAINER" sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select version_num from alembic_version"' \
  > "$dest/SCHEMA_VERSION"

echo "Done: $(du -sh "$dest" | cut -f1) in $dest (schema $(cat "$dest/SCHEMA_VERSION"))"
echo "Check it with: scripts/verify_backup.sh $dest"
