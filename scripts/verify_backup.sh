#!/usr/bin/env bash
# Prove a backup can be restored, without touching the live data.
#
#   scripts/verify_backup.sh backups/<UTC time>
#
# Checks the checksums, restores the database dump into a scratch database
# next to the live one, compares the row count of every table with the live
# database, counts the files in storage.tar, then drops the scratch database.
set -euo pipefail

DB_CONTAINER="${DB_CONTAINER:-cadvisor-postgres}"
src="${1:?usage: scripts/verify_backup.sh backups/<UTC time>}"
scratch="cadvisor_restore_check"

(cd "$src" && shasum -a 256 -c SHA256SUMS)

psql_in() { docker exec -i "$DB_CONTAINER" sh -c "psql -U \"\$POSTGRES_USER\" -d \"$1\" -v ON_ERROR_STOP=1 -tA $2"; }
counts() {
  psql_in "$1" "-c \"select string_agg(format('select %L, count(*) from %I', tablename, tablename), ' union all ' order by tablename) from pg_tables where schemaname = 'public'\"" \
    | psql_in "$1" "-F ' '"
}

trap 'psql_in postgres "-c \"drop database if exists $scratch\"" >/dev/null' EXIT
psql_in postgres "-c \"drop database if exists $scratch\" -c \"create database $scratch\"" >/dev/null
docker exec -i "$DB_CONTAINER" sh -c "pg_restore -U \"\$POSTGRES_USER\" -d $scratch --no-owner --exit-on-error" < "$src/database.dump"

live_db=$(docker exec "$DB_CONTAINER" sh -c 'echo $POSTGRES_DB')
restored=$(counts "$scratch")
tables=$(echo "$restored" | wc -l | tr -d ' ')
rows=$(echo "$restored" | awk '{s+=$2} END {print s}')
echo "Database restores cleanly: $tables tables, $rows rows."
if [ "$restored" = "$(counts "$live_db")" ]; then
  echo "Row counts match the live database."
else
  echo "Row counts differ from the live database (expected if it changed since the backup):"
  diff <(echo "$restored") <(counts "$live_db") || true
fi
echo "Stored files in the backup: $(tar -tf "$src/storage.tar" | wc -l | tr -d ' ')"
