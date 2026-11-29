import os
import shutil
import subprocess
import uuid
from types import SimpleNamespace

import psycopg
import pytest
from psycopg import sql

from scripts import backup


@pytest.fixture
def backup_databases(tmp_path, monkeypatch):
    if any(shutil.which(tool) is None for tool in ("age", "age-keygen", "pg_dump", "pg_restore")):
        pytest.fail(
            "Native age/age-keygen and PostgreSQL tools are required; the encrypted drill cannot be skipped."
        )
    source = os.environ["DATABASE_URL"]
    names = ["tsc_restore_backup_" + uuid.uuid4().hex, "tsc_restore_target_" + uuid.uuid4().hex]
    with psycopg.connect(source, autocommit=True) as admin:
        for name in names:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    # CLI connection parsing deliberately uses URLs, not libpq's key/value string.
    from urllib.parse import urlsplit, urlunsplit

    parts = urlsplit(source)
    urls = [urlunsplit(parts._replace(path="/" + name)) for name in names]
    identity = tmp_path / "fixture-identity"
    try:
        subprocess.run(["age-keygen", "-o", str(identity)], check=True, capture_output=True)
        recipient = subprocess.run(
            ["age-keygen", "-y", str(identity)], check=True, capture_output=True, text=True
        ).stdout.strip()
        monkeypatch.setenv("BACKUP_AGE_RECIPIENT", recipient)
        monkeypatch.setenv("BACKUP_AGE_IDENTITY", str(identity))
        monkeypatch.setenv("RESTORE_DATABASE_URL", urls[1])
        monkeypatch.setenv("APP_ENV", "staging")
        with psycopg.connect(urls[0]) as connection:
            connection.execute("CREATE TABLE case_probe (case_number text PRIMARY KEY, hours numeric)")
            connection.execute("INSERT INTO case_probe VALUES ('2610290040005678', 7.25)")
        yield urls
    finally:
        identity.unlink(missing_ok=True)
        with psycopg.connect(source, autocommit=True) as admin:
            for name in names:
                admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def test_atomic_encrypted_bundle_and_actual_restore(tmp_path, monkeypatch, backup_databases):
    directory = tmp_path / "encrypted"
    events = []

    def record(key):
        bundles = [path for path in directory.iterdir() if not path.name.startswith(".")]
        assert len(bundles) == 1
        ciphertext = next(bundles[0].glob("*.dump.age"))
        assert ciphertext.with_suffix(".manifest.json").is_file()
        if key == "last_backup":
            assert not list(directory.glob(".pending_*"))
        events.append(key)

    monkeypatch.setattr(backup, "record", record)
    path = backup.backup(directory, backup_databases[0])
    assert path.is_file() and path.parent.parent == directory
    pending = directory / ".pending_newer"
    pending.mkdir()
    (pending / "99999999.dump.age").write_bytes(b"unfinished")
    backup.restore_drill(directory, backup_databases[0])
    with psycopg.connect(backup_databases[1]) as connection:
        assert connection.execute("SELECT case_number, hours FROM case_probe").fetchone() == (
            "2610290040005678",
            7.25,
        )
    assert events == ["last_backup", "last_logical_restore_drill"]


def test_failed_encryption_has_no_publication_or_success(tmp_path, monkeypatch, backup_databases):
    directory = tmp_path / "encrypted"
    events = []
    monkeypatch.setattr(backup, "record", events.append)
    monkeypatch.setenv("BACKUP_AGE_RECIPIENT", "invalid-recipient")
    with pytest.raises(SystemExit, match="Backup failed"):
        backup.backup(directory, backup_databases[0])
    assert events == [] and list(directory.iterdir()) == []


def test_backup_connection_preserves_tls_and_external_password_lookup(monkeypatch):
    monkeypatch.delenv("PGPASSWORD", raising=False)
    monkeypatch.setenv("PGPASSFILE", "external-pgpass")
    env = backup.connection_env(
        "postgresql://worker@127.0.0.1:5432/teamscorecard?sslmode=verify-full&connect_timeout=10"
    )
    assert env["PGDATABASE"] == "teamscorecard" and env["PGUSER"] == "worker"
    assert env["PGSSLMODE"] == "verify-full" and env["PGCONNECT_TIMEOUT"] == "10"
    assert env["PGPASSFILE"] == "external-pgpass" and "PGPASSWORD" not in env


@pytest.mark.parametrize("fail", [False, True])
def test_posix_directory_flush_closes_descriptor_and_propagates_failure(tmp_path, monkeypatch, fail):
    calls = []

    def sync(descriptor):
        calls.append(("sync", descriptor))
        if fail:
            raise OSError("Directory sync failed.")

    monkeypatch.setattr(
        backup,
        "os",
        SimpleNamespace(
            name="posix",
            O_RDONLY=0,
            O_DIRECTORY=65536,
            open=lambda path, flags: 17,
            fsync=sync,
            close=lambda descriptor: calls.append(("close", descriptor)),
        ),
    )
    if fail:
        with pytest.raises(OSError, match="sync failed"):
            backup.flush_directory(tmp_path)
    else:
        backup.flush_directory(tmp_path)
    assert calls == [("sync", 17), ("close", 17)]
