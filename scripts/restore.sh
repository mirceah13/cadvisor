#!/usr/bin/env bash
# Restore a backup made by scripts/backup.sh into a CADVisor stack.
#
#   scripts/restore.sh backups/<UTC time> --replace-everything
#
# THIS REPLACES THE DATABASE of the target stack with the backup's, and adds
# the backup's stored files (overwriting files of the same name; files that are
# not in the backup are left). Stop the API and the worker first. It refuses
# to run without the flag, and asks for the database name to be typed.
set -euo pipefail

DB_CONTAINER="${DB_CONTAINER:-cadvisor-postgres}"
API_CONTAINER="${API_CONTAINER:-cadvisor-api}"
src="${1:?usage: scripts/restore.sh backups/<UTC time> --replace-everything}"
[ "${2:-}" = "--replace-everything" ] || { echo "Refusing: pass --replace-everything to overwrite the database in $DB_CONTAINER." >&2; exit 2; }

(cd "$src" && shasum -a 256 -c SHA256SUMS)
db=$(docker exec "$DB_CONTAINER" sh -c 'echo $POSTGRES_DB')
printf 'This replaces database "%s" in %s with the backup from %s.\nType the database name to go on: ' "$db" "$DB_CONTAINER" "$src"
read -r typed
[ "$typed" = "$db" ] || { echo "Not restored." >&2; exit 2; }

docker exec -i "$DB_CONTAINER" sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --exit-on-error' \
  < "$src/database.dump"
docker exec -i -w /app -e PYTHONPATH=/app "$API_CONTAINER" python scripts/storage_backup.py import < "$src/storage.tar"

echo "Restored. Schema in the backup: $(cat "$src/SCHEMA_VERSION"). Start the API: it migrates forward if the code is newer."
