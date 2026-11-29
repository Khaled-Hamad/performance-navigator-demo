from datetime import UTC, datetime
from pathlib import Path

import pytest
from django.db import connection

from teamscorecard.console.admin_views import readiness_checks
from teamscorecard.core.models import AppSetting


@pytest.mark.django_db
def test_logical_and_legacy_success_cannot_satisfy_physical_readiness():
    now = datetime.now(UTC).isoformat()
    for key in ("last_backup", "last_restore_drill", "last_logical_restore_drill"):
        AppSetting.objects.update_or_create(key=key, defaults={"value": now})
    checks = dict(readiness_checks())
    names = (
        "Physical backup within 26 hours",
        "Verified WAL arrival within 15 minutes",
        "Physical WAL/PITR drill within 35 days",
    )
    assert all(checks[name] is False for name in names)
    for key in ("last_physical_backup", "last_wal_check", "last_pitr_drill"):
        AppSetting.objects.update_or_create(key=key, defaults={"value": now})
    checks = dict(readiness_checks())
    assert all(checks[name] is True for name in names)


@pytest.mark.django_db
def test_physical_agent_metadata_statement_updates_real_postgresql():
    script = (Path(__file__).resolve().parents[2] / "deploy" / "backup-loop.sh").read_text(encoding="utf-8")
    statement = script.split("<<'SQL'\n", 1)[1].split("\nSQL", 1)[0]
    statement = statement.replace(":'full_at'", "%s").replace(":'wal_at'", "%s")
    now = datetime.now(UTC).isoformat()
    with connection.cursor() as cursor:
        cursor.execute(statement, [now, now])
        cursor.execute(statement, [now, now])
    for key in ("last_physical_backup", "last_wal_check"):
        row = AppSetting.objects.get(key=key)
        assert row.value == now and row.version == 2


@pytest.mark.django_db
def test_retention_alert_requires_physical_backup_not_fresh_logical_dump(settings):
    from django.core import mail

    from teamscorecard.jobs.retention import purge

    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.OPS_MAILBOX = "ops@example.com"
    settings.DEFAULT_FROM_EMAIL = "scorecard@example.com"
    now = datetime.now(UTC).isoformat()
    AppSetting.objects.create(key="last_backup", value=now)
    assert purge()["backup_overdue"] is True
    assert len(mail.outbox) == 1 and "physical backup" in mail.outbox[0].subject
    AppSetting.objects.create(key="last_physical_backup", value=now)
    assert purge()["backup_overdue"] is False
    assert len(mail.outbox) == 1
