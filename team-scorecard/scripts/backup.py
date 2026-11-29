"""Encrypted PostgreSQL logical backup / isolated restore drill.

Continuous WAL archiving is a separate, mandatory infrastructure gate.
"""

import argparse
import json
import os
import shutil
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict


def connection_env(url):
    parsed = urlsplit(url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ValueError("A PostgreSQL URL is required.")
    env = os.environ.copy()
    parameters = conninfo_to_dict(url)
    for option in psycopg.pq.Conninfo.get_defaults():
        key = option.keyword.decode()
        if key in parameters:
            if option.envvar is None:
                raise ValueError(f"Backup CLI cannot preserve connection option: {key}")
            env[option.envvar.decode()] = parameters[key]
    return env


def table_counts(connection):
    names = connection.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
    ).fetchall()
    return {
        name: connection.execute(
            sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(name))
        ).fetchone()[0]
        for (name,) in names
    }


def record(key):
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "teamscorecard.core.settings")
    django.setup()
    from teamscorecard.core.models import AppSetting

    AppSetting.objects.update_or_create(key=key, defaults={"value": datetime.now(UTC).isoformat()})


def flush_directory(path):
    if os.name == "posix":
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def backup(directory, source):
    recipient = os.environ.get("BACKUP_AGE_RECIPIENT")
    if not recipient:
        raise SystemExit("BACKUP_AGE_RECIPIENT is required. The private key must stay off the server.")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    name = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid.uuid4().hex
    pending = directory / (".pending_" + name)
    completed = directory / name
    pending.mkdir(mode=0o700)
    path = pending / (name + ".dump.age")
    manifest = path.with_suffix(".manifest.json")
    try:
        with psycopg.connect(source) as connection:
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            snapshot = connection.execute("SELECT pg_export_snapshot()").fetchone()[0]
            counts = table_counts(connection)
            with path.open("xb") as output:
                with subprocess.Popen(
                    ["pg_dump", "--format=custom", "--no-owner", "--no-acl", "--snapshot", snapshot],
                    env=connection_env(source),
                    stdout=subprocess.PIPE,
                ) as dump:
                    with subprocess.Popen(
                        ["age", "--encrypt", "--recipient", recipient], stdin=dump.stdout, stdout=output
                    ) as encrypt:
                        dump.stdout.close()
                        encryption_status = encrypt.wait()
                    dump_status = dump.wait()
                output.flush()
                os.fsync(output.fileno())
            if dump_status or encryption_status:
                raise SystemExit("Backup failed; no success timestamp was recorded.")
        with manifest.open("x", encoding="utf-8") as output:
            json.dump({"format": 2, "counts": counts, "file": path.name}, output, indent=2)
            output.flush()
            os.fsync(output.fileno())
        # Publish the ciphertext and manifest together, never a half-written final backup.
        flush_directory(pending)
        pending.rename(completed)
        flush_directory(directory)
    finally:
        if pending.exists():
            path.unlink(missing_ok=True)
            manifest.unlink(missing_ok=True)
            pending.rmdir()
    path = completed / path.name
    record("last_backup")
    print(f"Encrypted backup completed: {path.name}. Copy it and its manifest to independent storage.")
    return path


def restore_drill(directory, source):
    if os.environ.get("APP_ENV") not in {"development", "staging"}:
        raise SystemExit("Restore drills must run in explicit development or staging.")
    target = os.environ.get("RESTORE_DATABASE_URL")
    identity = os.environ.get("BACKUP_AGE_IDENTITY")
    if not target or not identity:
        raise SystemExit("RESTORE_DATABASE_URL and external BACKUP_AGE_IDENTITY are required.")
    source_parts, target_parts = urlsplit(source), urlsplit(target)
    if not target_parts.path.lstrip("/").startswith("tsc_restore_") or (
        source_parts.hostname,
        source_parts.port,
        source_parts.path,
    ) == (target_parts.hostname, target_parts.port, target_parts.path):
        raise SystemExit("Refusing unsafe restore target: use a distinct, empty tsc_restore_* database.")
    with psycopg.connect(target) as connection:
        if table_counts(connection):
            raise SystemExit("Restore target is not empty. Refusing to overwrite any existing tables.")
    paths = sorted(
        [
            *directory.glob("*.dump.age"),
            *(path for path in directory.glob("*/*.dump.age") if not path.parent.name.startswith(".")),
        ],
        key=lambda path: path.name,
    )
    if not paths:
        raise SystemExit("No encrypted backup to restore.")
    path = paths[-1]
    manifest = json.loads(path.with_suffix(".manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") not in {1, 2} or manifest.get("file") != path.name:
        raise SystemExit("Backup manifest format or filename does not match the ciphertext.")
    started = datetime.now(UTC)
    with subprocess.Popen(
        ["age", "--decrypt", "--identity", identity, str(path)], stdout=subprocess.PIPE
    ) as decrypt:
        result = subprocess.run(
            [
                "pg_restore",
                "--no-owner",
                "--no-acl",
                "--exit-on-error",
                "--dbname",
                connection_env(target)["PGDATABASE"],
            ],
            env=connection_env(target),
            stdin=decrypt.stdout,
            check=False,
        )
        decrypt.stdout.close()
        decrypt_status = decrypt.wait()
    if result.returncode or decrypt_status:
        raise SystemExit(
            "Restore failed. Target is retained for investigation; no success evidence was recorded."
        )
    with psycopg.connect(target) as connection:
        if table_counts(connection) != manifest["counts"]:
            raise SystemExit("Restored table counts do not match the consistent backup snapshot.")
    duration = (datetime.now(UTC) - started).total_seconds()
    if duration > 4 * 3600:
        raise SystemExit("Restore exceeded the four-hour RTO.")
    record("last_logical_restore_drill")
    print(
        f"Logical restore passed: matching table counts; {duration:.1f} seconds. This is not WAL/PITR evidence."
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["backup", "restore-drill"])
    args = parser.parse_args()
    needed = ["age", "pg_dump" if args.action == "backup" else "pg_restore"]
    missing = [tool for tool in needed if shutil.which(tool) is None]
    if missing:
        raise SystemExit("Required backup tools unavailable: " + ", ".join(missing))
    directory = os.environ.get("BACKUP_DIRECTORY")
    source = os.environ.get("DATABASE_URL")
    if not directory or not source:
        raise SystemExit("BACKUP_DIRECTORY and DATABASE_URL are required.")
    (backup if args.action == "backup" else restore_drill)(Path(directory), source)


if __name__ == "__main__":
    main()
