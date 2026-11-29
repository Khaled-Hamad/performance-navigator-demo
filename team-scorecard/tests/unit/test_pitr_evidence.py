import copy
from datetime import UTC, datetime, timedelta

import pytest

from scripts import pitr_drill

IMAGES = {
    key: "registry/" + key.lower() + "@sha256:" + str(index) * 64
    for index, key in enumerate(pitr_drill.IMAGE_KEYS, 1)
}


def report():
    now = datetime.now(UTC)
    return {
        "kind": "physical_wal_pitr",
        "status": "passed",
        "images": IMAGES,
        "started_at": (now - timedelta(seconds=20)).isoformat(),
        "created_at": now.isoformat(),
        "recovery_paused": True,
        "schema_matches": True,
        "rpo_seconds": 10,
        "rto_seconds": 20,
        "before_commit": (now - timedelta(seconds=45)).isoformat(),
        "replayed_at": (now - timedelta(seconds=40)).isoformat(),
        "target": (now - timedelta(seconds=35)).isoformat(),
        "after_commit": (now - timedelta(seconds=32)).isoformat(),
        "source_commit": (now - timedelta(seconds=30)).isoformat(),
        "sentinels": {"before_present": True, "after_absent": True},
        "counts": {"org_engineer": 10, "daylog_dailylog": 10, "tsc_pitr_probe": 1},
        "expected_counts": {"org_engineer": 10, "daylog_dailylog": 10, "tsc_pitr_probe": 1},
    }


def test_physical_evidence_checks_observed_commit_times_and_limits():
    pitr_drill.validate_report(report(), IMAGES)


@pytest.mark.parametrize(
    "patch",
    [
        {"kind": "logical_restore"},
        {"status": "failed"},
        {"recovery_paused": False},
        {"schema_matches": False},
        {"rpo_seconds": 901},
        {"rto_seconds": 14401},
        {"rpo_seconds": float("nan")},
        {"rto_seconds": True},
        {"rpo_seconds": 9},
        {"sentinels": {"before_present": True, "after_absent": False}},
        {"sentinels": {"before_present": 1, "after_absent": 1}},
        {"expected_counts": {"org_engineer": 11}},
        {"counts": {}},
        {"target": "2026-10-29T12:00:00"},
        {"images": {**IMAGES, "TSC_POSTGRES_IMAGE": "changed"}},
    ],
)
def test_incomplete_or_logical_evidence_cannot_pass(patch):
    value = copy.deepcopy(report())
    value.update(patch)
    with pytest.raises(ValueError):
        pitr_drill.validate_report(value, IMAGES)


def test_drill_without_operator_inputs_does_not_touch_source_or_record_success(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.delenv("PITR_SOURCE_DATABASE_URL", raising=False)
    monkeypatch.setattr(pitr_drill, "record", lambda key: pytest.fail("Unexpected success marker."))
    monkeypatch.setattr(pitr_drill.psycopg, "connect", lambda *a, **k: pytest.fail("Unexpected connection."))
    with pytest.raises(KeyError, match="PITR_SOURCE_DATABASE_URL"):
        pitr_drill.run_drill()


@pytest.mark.parametrize("fail_restore", [False, True])
def test_orchestration_uses_read_only_source_and_new_isolated_project(tmp_path, monkeypatch, fail_restore):
    import json
    import subprocess
    import uuid
    from types import SimpleNamespace

    monkeypatch.chdir(tmp_path)
    value = report()
    before, after = uuid.uuid4(), uuid.uuid4()
    expected = tmp_path / "expected.json"
    expected.write_text(
        json.dumps(
            {
                "before_id": str(before),
                "after_id": str(after),
                "database": "teamscorecard",
                "counts": value["counts"],
            }
        ),
        encoding="utf-8",
    )
    for key, setting in {
        **IMAGES,
        "APP_ENV": "staging",
        "PITR_SOURCE_DATABASE_URL": "postgresql://localhost/teamscorecard",
        "RESTORE_TARGET": value["target"],
        "PITR_EXPECTATIONS": str(expected),
    }.items():
        monkeypatch.setenv(key, setting)
    statements, commands, markers = [], [], []

    class Source:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, statement, params=None):
            statements.append(statement)
            if statement == "SHOW track_commit_timestamp":
                return SimpleNamespace(fetchone=lambda: ("on",))
            if "WHERE id" in statement:
                assert params == ([before, after],)
                return SimpleNamespace(
                    fetchall=lambda: [
                        (before, pitr_drill.instant(value["before_commit"])),
                        (after, pitr_drill.instant(value["after_commit"])),
                    ]
                )
            if "pg_last_committed_xact" in statement:
                return SimpleNamespace(fetchone=lambda: (pitr_drill.instant(value["source_commit"]),))
            return None

    def execute(command, deadline):
        commands.append(command)
        if "up" in command and fail_restore:
            raise subprocess.CalledProcessError(1, command)
        if "inspect" in command:
            return IMAGES["TSC_POSTGRES_IMAGE"]
        if "ps" in command:
            return "a" * 64
        if "psql" in command:
            statement = command[-1]
            if "pg_is_in_recovery" in statement:
                return json.dumps(
                    {
                        "in_recovery": True,
                        "paused": True,
                        "archive_mode": "off",
                        "replayed_at": value["replayed_at"],
                    }
                )
            if "before_present" in statement:
                return json.dumps(value["sentinels"])
            if "pg_tables" in statement:
                return json.dumps(sorted(value["counts"]))
            return "1" if '"tsc_pitr_probe"' in statement else "10"
        return ""

    monkeypatch.setattr(pitr_drill.psycopg, "connect", lambda *args, **kwargs: Source())
    monkeypatch.setattr(pitr_drill, "execute", execute)
    monkeypatch.setattr(pitr_drill, "record", markers.append)
    if fail_restore:
        with pytest.raises(subprocess.CalledProcessError):
            pitr_drill.run_drill()
        assert markers == [] and not (tmp_path / "artifacts").exists()
    else:
        pitr_drill.run_drill()
        published = json.loads((tmp_path / "artifacts" / "pitr-drill.json").read_text(encoding="utf-8"))
        pitr_drill.validate_report(published, IMAGES)
        assert markers == ["last_pitr_drill"]
    assert statements[0] == "SET TRANSACTION READ ONLY"
    assert all(not statement.startswith(("INSERT", "UPDATE", "DELETE", "CREATE")) for statement in statements)
    assert any("teamscorecard-pitr-" in argument for command in commands for argument in command)
    assert not any("down" in command or "--delta" in command for command in commands)
