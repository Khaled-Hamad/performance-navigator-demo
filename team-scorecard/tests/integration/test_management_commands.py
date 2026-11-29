import json
from datetime import date, timedelta
from io import StringIO

import pytest
import time_machine
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from teamscorecard.accounts.models import ApiToken, Invitation
from teamscorecard.accounts.services import token_hash
from teamscorecard.jobs.models import JobRun
from teamscorecard.org.models import Engineer, JobRole, KpiTarget, SupportTeam
from teamscorecard.scorecards.models import WeeklyScorecard

pytestmark = pytest.mark.django_db
TODAY = date(2026, 10, 29)


def command(name, *args):
    output = StringIO()
    call_command(name, *args, stdout=output)
    return output.getvalue()


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_actual_bootstrap_upgrade_invitations_and_production_guards(actors, settings):
    settings.APP_ENV = "development"
    settings.EMAIL_HOST = "fixture.example.com"
    email = "fictional-bootstrap@example.com"
    output = command("tsc_bootstrap", "--admin-email", email, "--me-as-engineer")
    assert "Schema / roles / settings / reference data: created or preserved" in output
    invitation = Invitation.objects.get(email=email)
    assert set(invitation.roles) == {"ops_admin", "team_manager", "engineer"}
    assert Engineer.objects.filter(email=email, user__isnull=True).exists()
    team = SupportTeam.objects.get(name="Exchange Online - Cairo A")
    team.min_staffing = 17
    team.save()
    output = command("tsc_bootstrap", "--update", "--admin-email", email)
    team.refresh_from_db()
    assert team.min_staffing == 17 and "active invitation preserved" in output
    assert Invitation.objects.filter(email=email).count() == 1
    assert "existing account" in command("tsc_bootstrap", "--admin-email", actors["ops"].email)
    command("tsc_bootstrap", "--sample-data", "--sample-accounts")
    assert not actors["category"].timeentry_set.filter(engineer__is_sample=True).exists()
    count = Invitation.objects.count()
    command("tsc_bootstrap", "--sample-data", "--sample-accounts")
    assert Invitation.objects.count() == count and count > 1
    with pytest.raises(CommandError, match="requires"):
        command("tsc_bootstrap", "--me-as-engineer")
    settings.APP_ENV = "production"
    for flag in ("--sample-data", "--sample-accounts", "--me-as-engineer"):
        with pytest.raises(CommandError, match="forbidden"):
            command("tsc_bootstrap", flag, "--admin-email", email)


def test_reference_round_trip_excludes_personal_links_and_rolls_back_invalid_imports(actors, tmp_path):
    target_values = {
        "kpi": "utilization",
        "target": 80,
        "amber": 70,
        "red": 60,
        "direction": "higher_is_better",
    }
    KpiTarget.objects.create(
        name="Private individual target", scope="engineer", engineer=actors["employee"], **target_values
    )
    KpiTarget.objects.create(name="Portable team target", scope="team", team=actors["team"], **target_values)
    path = tmp_path / "references.json"
    assert "accounts and secrets excluded" in command("tsc_reference", "export", str(path))
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert all(row["model"] != "engineer" for row in payload["rows"])
    assert "Private individual target" not in path.read_text(encoding="utf-8")
    assert all("manager" not in row["fields"] and "engineer" not in row["fields"] for row in payload["rows"])
    assert "transactionally" in command("tsc_reference", "import", str(path))
    actors["team"].refresh_from_db()
    assert actors["team"].manager_id == actors["manager"].pk
    invalid = (
        ({"format": 2, "rows": []}, "Unsupported"),
        ({"format": 1, "rows": [{"model": "user", "fields": {}}]}, "Non-reference"),
        (
            {
                "format": 1,
                "rows": [
                    {"model": "jobrole", "fields": {"name": "Must roll back"}},
                    {"model": "supportteam", "fields": {"manager": "forbidden"}},
                ],
            },
            "linkage",
        ),
    )
    for data, message in invalid:
        path.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(CommandError, match=message):
            command("tsc_reference", "import", str(path))
    assert not JobRole.objects.filter(name="Must roll back").exists()


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_manual_jobs_recompute_preserves_comments_and_fails_closed(actors, settings):
    settings.APP_ENV = "development"
    with pytest.raises(CommandError, match="staging"):
        command("run_job", "F1", "--simulate-failure")
    with pytest.raises(CommandError, match="event-driven"):
        command("run_job", "F7")
    with pytest.raises(CommandError, match="No matching"):
        command("run_job", "F1", "--team", "Unknown fictional team")
    command("run_job", "F1", "--team", actors["team"].name, "--date", TODAY.isoformat())
    run = JobRun.objects.get(job_code="F1", team=actors["team"])
    assert run.status == "succeeded"
    command("run_job", "F1", "--team", actors["team"].name, "--week-start", TODAY.isoformat())
    assert JobRun.objects.filter(job_code="F1", team=actors["team"]).count() == 1
    settings.APP_ENV = "staging"
    with pytest.raises(RuntimeError, match="Simulated"):
        command("run_job", "F2", "--team", actors["team"].name, "--simulate-failure")
    assert JobRun.objects.get(job_code="F2").status == "failed"
    assert "disabled" in command("run_job", "housekeeping")
    args = ("--from", "2026-10-18", "--to", "2026-10-25", "--team", actors["team"].name)
    command("tsc_recompute_scorecards", *args)
    count = WeeklyScorecard.objects.count()
    row = WeeklyScorecard.objects.filter(engineer=actors["employee"]).first()
    row.manager_comment, row.acknowledged = "Preserve the coaching context.", True
    row.save()
    command("tsc_recompute_scorecards", *args)
    row.refresh_from_db()
    assert WeeklyScorecard.objects.count() == count
    assert row.manager_comment == "Preserve the coaching context." and row.acknowledged
    with pytest.raises(CommandError, match="precede"):
        command("tsc_recompute_scorecards", "--from", "2026-10-29", "--to", "2026-10-01")
    with pytest.raises(CommandError, match="blocked"):
        command("tsc_check")


def test_sample_removal_only_deletes_marked_example_profiles_and_revokes_accounts(actors):
    sample, marked_external, real = actors["employee"], actors["peer_profile"], actors["outsider"]
    sample.is_sample = True
    sample.save()
    marked_external.is_sample = True
    marked_external.email = "fictional-external@invalid.example"
    marked_external.save()
    account = sample.user
    previous_version = account.security_version
    token = ApiToken.objects.create(
        user=account,
        name="Fixture",
        token_hash=token_hash("fictional-token"),
        scopes=["my:read"],
        expires_at=timezone.now() + timedelta(hours=1),
    )
    assert "Removed 1" in command("tsc_remove_sample_data")
    assert not Engineer.objects.filter(pk=sample.pk).exists()
    assert Engineer.objects.filter(pk=marked_external.pk).exists()
    assert Engineer.objects.filter(pk=real.pk).exists()
    account.refresh_from_db()
    token.refresh_from_db()
    assert not account.is_active and account.security_version > previous_version
    assert token.revoked_at is not None
