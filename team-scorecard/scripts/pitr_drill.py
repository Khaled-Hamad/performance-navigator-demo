"""Isolated physical replay verification; never creates or mutates source probes."""

import json
import math
import os
import re
import subprocess
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

if __package__:
    from scripts.backup import flush_directory, record
else:
    from backup import flush_directory, record

IMAGE_KEYS = ("TSC_IMAGE", "TSC_POSTGRES_IMAGE", "CADDY_IMAGE")


def instant(value):
    if not isinstance(value, str):
        raise ValueError("A UTC timestamp string is required.")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset().total_seconds() != 0:
        raise ValueError("PITR timestamps must have an explicit UTC offset.")
    return parsed


def validate_report(data, images):
    if not isinstance(data, dict):
        raise ValueError("Structured physical PITR evidence is required.")
    if data.get("kind") != "physical_wal_pitr" or data.get("images") != images:
        raise ValueError("WAL evidence must be physical PITR for these immutable images.")
    if (
        data.get("status") != "passed"
        or data.get("recovery_paused") is not True
        or data.get("schema_matches") is not True
    ):
        raise ValueError("Successful, paused physical recovery is required.")
    for key, limit in (("rpo_seconds", 900), ("rto_seconds", 14400)):
        value = data.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= limit:
            raise ValueError(f"Physical drill exceeded or omitted {key}.")
    target, before, after, replayed, source = (
        instant(data[key])
        for key in ("target", "before_commit", "after_commit", "replayed_at", "source_commit")
    )
    if not before <= replayed <= target < after <= source:
        raise ValueError("Source commits and recovered replay do not bracket the target.")
    if abs((source - replayed).total_seconds() - data["rpo_seconds"]) > 0.001:
        raise ValueError("RPO does not match the observed source/replay commit timestamps.")
    sentinels = data.get("sentinels")
    if (
        not isinstance(sentinels, dict)
        or set(sentinels) != {"before_present", "after_absent"}
        or any(value is not True for value in sentinels.values())
    ):
        raise ValueError("Pre/post-target sentinel verification is required.")
    counts = data.get("counts")
    if (
        not isinstance(counts, dict)
        or not {"org_engineer", "daylog_dailylog", "tsc_pitr_probe"}.issubset(counts)
        or counts != data.get("expected_counts")
    ):
        raise ValueError("Restored table counts must match the operator's target expectations.")
    if any(
        not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", name) or type(count) is not int or count < 0
        for mapping in (counts, data["expected_counts"])
        for name, count in mapping.items()
    ):
        raise ValueError("Invalid table-count evidence.")
    completed = instant(data["created_at"])
    now = datetime.now(UTC)
    if not now - timedelta(hours=24) <= instant(data["started_at"]) <= completed <= now:
        raise ValueError("Invalid drill completion time.")
    if abs((completed - instant(data["started_at"])).total_seconds() - data["rto_seconds"]) > 1:
        raise ValueError("RTO does not match the complete drill timestamps.")


def execute(command, deadline):
    result = subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=max(1, deadline - time.monotonic()),
    )
    return result.stdout.strip()


def run_drill():
    started, deadline = datetime.now(UTC), time.monotonic() + 14400
    if os.environ.get("APP_ENV") not in {"development", "staging"}:
        raise ValueError("A physical drill requires explicit development/staging.")
    source_url = os.environ["PITR_SOURCE_DATABASE_URL"]
    target = instant(os.environ["RESTORE_TARGET"])
    expectations = json.loads(Path(os.environ["PITR_EXPECTATIONS"]).read_text(encoding="utf-8"))
    before_id, after_id = (uuid.UUID(expectations[key]) for key in ("before_id", "after_id"))
    if before_id == after_id or not expectations.get("counts"):
        raise ValueError("Distinct source probes and nonempty target counts are required.")
    if not {"org_engineer", "daylog_dailylog", "tsc_pitr_probe"}.issubset(expectations["counts"]):
        raise ValueError("Expectations must include the application schema and sentinel table.")
    if conninfo_to_dict(source_url).get("dbname") != expectations["database"]:
        raise ValueError("Source and recovered database names must match.")
    images = {key: os.environ[key] for key in IMAGE_KEYS}
    if any(not re.fullmatch(r"[^@\s]+@sha256:[0-9a-f]{64}", value) for value in images.values()):
        raise ValueError("All three image references must be digest-pinned.")
    with psycopg.connect(source_url, connect_timeout=10) as connection:
        connection.execute("SET TRANSACTION READ ONLY")
        connection.execute("SET LOCAL statement_timeout = '10s'")
        connection.execute("SET LOCAL TIME ZONE 'UTC'")
        if connection.execute("SHOW track_commit_timestamp").fetchone()[0] != "on":
            raise ValueError("Source commit tracking must already be enabled by the operator.")
        commits = dict(
            connection.execute(
                "SELECT id, pg_xact_commit_timestamp(xmin) FROM public.tsc_pitr_probe WHERE id = ANY(%s)",
                ([before_id, after_id],),
            ).fetchall()
        )
        source_commit = connection.execute("SELECT timestamp FROM pg_last_committed_xact()").fetchone()[0]
    if not commits.get(before_id) or not commits.get(after_id) or not source_commit:
        raise ValueError("Both recent, committed source probes must exist.")
    if not commits[before_id] <= target < commits[after_id] <= source_commit:
        raise ValueError("Actual source commits must bracket the PITR target.")
    overlay = os.environ.get("PITR_STORAGE", "s3")
    if overlay not in {"s3", "posix"}:
        raise ValueError("PITR_STORAGE must be s3 or posix.")
    # A new project name always creates new volumes; retained failed drills are never overwritten.
    project = "teamscorecard-pitr-" + uuid.uuid4().hex
    compose = [
        "docker",
        "compose",
        "-p",
        project,
        "-f",
        "deploy/compose.restore.yaml",
        "-f",
        f"deploy/compose.restore.{overlay}.yaml",
    ]
    execute([*compose, "config", "--quiet"], deadline)
    execute([*compose, "up", "-d", "--wait", "--wait-timeout", "14400"], deadline)
    container = execute([*compose, "ps", "-q", "recovered-db"], deadline)
    if not re.fullmatch(r"[0-9a-f]{12,64}", container):
        raise ValueError("A single recovered database container is required.")
    actual_image = execute(["docker", "inspect", "--format", "{{.Config.Image}}", container], deadline)
    if actual_image != images["TSC_POSTGRES_IMAGE"]:
        raise ValueError("Recovered database does not run the specified immutable image.")
    database = expectations["database"]
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", database):
        raise ValueError("Invalid recovered database name.")

    def query(statement):
        return json.loads(
            execute(
                [
                    *compose,
                    "exec",
                    "-T",
                    "recovered-db",
                    "psql",
                    "-X",
                    "-U",
                    "postgres",
                    "-h",
                    "/var/run/postgresql",
                    "-d",
                    database,
                    "-v",
                    "ON_ERROR_STOP=1",
                    "-A",
                    "-t",
                    "-c",
                    statement,
                ],
                deadline,
            )
        )

    while True:
        state = query(
            "SELECT json_build_object('in_recovery', pg_is_in_recovery(), "
            "'paused', pg_is_wal_replay_paused(), 'replayed_at', pg_last_xact_replay_timestamp(), "
            "'archive_mode', current_setting('archive_mode'))"
        )
        if state["in_recovery"] is not True or state["archive_mode"] != "off":
            raise ValueError("Recovered database must remain in recovery with re-archiving off.")
        if state["paused"] is True:
            break
        if time.monotonic() >= deadline:
            raise TimeoutError("Recovery did not pause within the four-hour budget.")
        time.sleep(1)
    sentinels = query(
        sql.SQL(
            "SELECT json_build_object('before_present', EXISTS(SELECT 1 FROM public.tsc_pitr_probe "
            "WHERE id = {}), 'after_absent', NOT EXISTS(SELECT 1 FROM public.tsc_pitr_probe WHERE id = {}))"
        )
        .format(sql.Literal(before_id), sql.Literal(after_id))
        .as_string()
    )
    tables = query(
        "SELECT coalesce(json_agg(tablename ORDER BY tablename), '[]'::json) "
        "FROM pg_tables WHERE schemaname = 'public'"
    )
    if set(tables) != set(expectations["counts"]):
        raise ValueError("Recovered public schema does not match the complete target table inventory.")
    counts = {}
    for name in expectations["counts"]:
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", name):
            raise ValueError("Invalid expected public table name.")
        counts[name] = query(
            sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(name)).as_string()
        )
    completed = datetime.now(UTC)
    report = {
        "kind": "physical_wal_pitr",
        "status": "passed",
        "images": images,
        "project": project,
        "started_at": started.isoformat(),
        "created_at": completed.isoformat(),
        "target": target.isoformat(),
        "before_commit": commits[before_id].isoformat(),
        "after_commit": commits[after_id].isoformat(),
        "source_commit": source_commit.isoformat(),
        "replayed_at": state["replayed_at"],
        "recovery_paused": True,
        "schema_matches": True,
        "sentinels": sentinels,
        "counts": counts,
        "expected_counts": expectations["counts"],
        "rpo_seconds": (source_commit - instant(state["replayed_at"])).total_seconds(),
        "rto_seconds": (completed - started).total_seconds(),
    }
    validate_report(report, images)
    destination = Path("artifacts/pitr-drill.json")
    destination.parent.mkdir(exist_ok=True)
    pending = destination.with_name(".pitr-" + uuid.uuid4().hex + ".pending")
    try:
        with pending.open("x", encoding="utf-8") as output:
            json.dump(report, output, indent=2)
            output.flush()
            os.fsync(output.fileno())
        pending.replace(destination)
        flush_directory(destination.parent)
    finally:
        pending.unlink(missing_ok=True)
    record("last_pitr_drill")
    print(f"Physical PITR passed; evidence: {destination}. Retained isolated project: {project}.")


if __name__ == "__main__":
    try:
        run_drill()
    except (KeyError, ValueError, OSError, psycopg.Error, subprocess.SubprocessError) as error:
        raise SystemExit(
            f"Physical PITR failed ({type(error).__name__}); no success marker recorded. "
            "Inspect the retained teamscorecard-pitr-* project and external configuration."
        ) from error
