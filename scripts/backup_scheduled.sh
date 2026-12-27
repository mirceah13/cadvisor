#!/usr/bin/env bash
# The backup to put on a clock: take one, prove it restores, keep the recent
# ones, and leave a mark that monitoring can read.
#
#   scripts/backup_scheduled.sh [destination folder]        default: backups/
#
# From cron, nightly at 02:30 (the purge job runs at 03:15):
#
#   30 2 * * *  cd /srv/cadvisor && scripts/backup_scheduled.sh /var/backups/cadvisor >> /var/log/cadvisor-backup.log 2>&1
#
# What it does, in order:
#   1. scripts/backup.sh          database dump + every stored file + checksums
#   2. scripts/verify_backup.sh   restores the dump into a scratch database and compares
#   3. BACKUP_COPY_CMD, if set    run with the new backup's folder as its argument, to
#                                 copy it somewhere else (another machine, object storage)
#   4. removes backups older than BACKUP_KEEP_DAYS (default 14), never the newest
#   5. writes <destination>/LAST_OK with the time and the backup's folder
#
# Anything failing stops the script with a non-zero exit before LAST_OK is
# touched and before anything old is removed: alert on LAST_OK being older
# than a day and a half.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
root="${1:-backups}"
keep_days="${BACKUP_KEEP_DAYS:-14}"

case "$keep_days" in ''|*[!0-9]*) echo "BACKUP_KEEP_DAYS must be a whole number of days" >&2; exit 2 ;; esac
[ "$keep_days" -ge 1 ] || { echo "BACKUP_KEEP_DAYS must be at least 1" >&2; exit 2; }

mkdir -p "$root"
"$here/backup.sh" "$root"
# The folder backup.sh just made: named by UTC time, so the last in order is the newest
newest="$(find "$root" -mindepth 1 -maxdepth 1 -type d -name '20[0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z' | sort | tail -1)"
[ -n "$newest" ] || { echo "No backup folder was written under $root" >&2; exit 1; }

"$here/verify_backup.sh" "$newest"

if [ -n "${BACKUP_COPY_CMD:-}" ]; then
  echo "Copying elsewhere: $BACKUP_COPY_CMD $newest"
  # Word-splitting on purpose: the setting is a command with its arguments
  # shellcheck disable=SC2086
  $BACKUP_COPY_CMD "$newest"
fi

# Only folders with a backup's name are ever removed, and never the one just made
find "$root" -mindepth 1 -maxdepth 1 -type d -name '20[0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z' -mtime "+$keep_days" \
  | while read -r old; do
      [ "$old" = "$newest" ] && continue
      echo "Removing backup older than $keep_days days: $old"
      rm -rf -- "$old"
    done

printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$newest" > "$root/LAST_OK"
echo "Backup complete and verified: $newest"
