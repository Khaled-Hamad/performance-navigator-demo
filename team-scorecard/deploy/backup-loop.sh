#!/bin/sh
set -eu
export TZ=UTC LC_ALL=C
status=/run/teamscorecard-backup
test -w "$status"
/usr/local/bin/tsc-pgbackrest --stanza=teamscorecard stanza-create
while :; do
    day=$(date -u +%Y-%m-%d)
    month=$(date -u +%Y-%m)
    if ! test -f "$status/full-at" || ! test -f "$status/daily" || ! test "$(cat "$status/daily")" = "$day"; then
        /usr/local/bin/tsc-pgbackrest --stanza=teamscorecard --repo=1 --type=full backup
        date -u +%Y-%m-%dT%H:%M:%SZ > "$status/full-at.pending"
        mv "$status/full-at.pending" "$status/full-at"
        printf '%s\n' "$day" > "$status/daily.pending"
        mv "$status/daily.pending" "$status/daily"
    fi
    if ! test -f "$status/monthly" || ! test "$(cat "$status/monthly")" = "$month"; then
        /usr/local/bin/tsc-pgbackrest --stanza=teamscorecard --repo=2 --type=full backup
        printf '%s\n' "$month" > "$status/monthly.pending"
        mv "$status/monthly.pending" "$status/monthly"
    fi
    # check forces a WAL switch and verifies arrival in every configured repository.
    /usr/local/bin/tsc-pgbackrest --stanza=teamscorecard check
    date -u +%Y-%m-%dT%H:%M:%SZ > "$status/wal-ok.pending"
    mv "$status/wal-ok.pending" "$status/wal-ok"
    # Initial backups precede bootstrap; publish application metadata only once its table exists.
    application_ready=$(psql -X -h /var/run/postgresql -U postgres -d teamscorecard -At -v ON_ERROR_STOP=1 -c "SELECT to_regclass('public.core_appsetting') IS NOT NULL")
    if test "$application_ready" = t; then
        psql -X -h /var/run/postgresql -U postgres -d teamscorecard -v ON_ERROR_STOP=1 \
            -v "full_at=$(cat "$status/full-at")" -v "wal_at=$(cat "$status/wal-ok")" <<'SQL'
INSERT INTO public.core_appsetting (id, version, created_at, updated_at, key, value)
VALUES
    (gen_random_uuid(), 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 'last_physical_backup', to_jsonb(:'full_at'::text)),
    (gen_random_uuid(), 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 'last_wal_check', to_jsonb(:'wal_at'::text))
ON CONFLICT (key) DO UPDATE
SET value = EXCLUDED.value, updated_at = CURRENT_TIMESTAMP, version = core_appsetting.version + 1;
SQL
    fi
    sleep 300
done
