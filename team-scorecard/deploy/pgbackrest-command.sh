#!/bin/sh
set -eu
config=/etc/pgbackrest/pgbackrest.conf
test -r "$config"
if grep -Eq '^[[:space:]]*(archive-push-queue-max|archive-queue-max)[[:space:]]*=' "$config"; then
    echo "WAL-dropping queue limits are forbidden." >&2
    exit 1
fi
option() {
    awk -F= -v name="$1" '
        { key=$1; gsub(/^[[:space:]]+|[[:space:]]+$/, "", key) }
        key == name {
            value=$2; gsub(/^[[:space:]]+|[[:space:]]+$/, "", value); print value
        }' "$config"
}
for number in 1 2; do
    type=$(option "repo${number}-type")
    case "$type" in
        posix|s3) ;;
        *) echo "Only explicit POSIX or S3 backup repositories are supported." >&2; exit 1 ;;
    esac
    if [ "$type" = posix ]; then
        path=$(option "repo${number}-path")
        expected=/var/lib/pgbackrest/daily
        if [ "$number" = 2 ]; then expected=/var/lib/pgbackrest/monthly; fi
        if [ "$path" != "$expected" ] || ! awk -v path="$expected" '
            $5 == path { found=1 } END { exit !found }' /proc/self/mountinfo; then
            echo "POSIX backup repositories require explicit independent storage mounts." >&2
            exit 1
        fi
    fi
done
exec pgbackrest --repo1-cipher-type=aes-256-cbc --repo2-cipher-type=aes-256-cbc \
    --repo1-storage-verify-tls --repo2-storage-verify-tls --no-archive-async "$@"
