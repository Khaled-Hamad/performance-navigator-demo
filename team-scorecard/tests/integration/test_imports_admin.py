import csv
import io
from datetime import date

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from teamscorecard.accounts.models import Invitation, SecurityEvent
from teamscorecard.accounts.services import issue_invitation, token_hash
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from teamscorecard.setup.imports import COLUMNS, apply, preview
from tests.http import response_body

pytestmark = pytest.mark.django_db


def document(kind, *rows):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=COLUMNS[kind])
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def test_schedule_import_preview_shows_rows_and_requires_explicit_leave_override(actors, signed_client):
    person = actors["employee"]
    leave = LeaveRequest.objects.create(
        engineer=person,
        leave_type="annual",
        status="approved",
        start_date=date(2026, 10, 29),
        end_date=date(2026, 10, 29),
    )
    row = ScheduleDay.objects.create(
        engineer=person,
        date=leave.start_date,
        availability="annual_leave",
        source="leave_approval",
        leave_request=leave,
    )
    client = signed_client(actors["ops"])
    assert (
        client.get("/console/admin/imports?kind=schedules", secure=True).context["form"].initial["kind"]
        == "schedules"
    )
    assert client.get("/console/admin/imports?kind=invalid", secure=True).status_code == 400
    data = document(
        "schedules",
        {
            "engineer_email": person.email,
            "date": "2026-10-29",
            "availability": "remote",
            "planned_hours": "6",
            "notes": "Safe roster note",
        },
    )
    response = client.post(
        "/console/admin/imports?kind=schedules",
        {
            "kind": "schedules",
            "file": SimpleUploadedFile("schedules.csv", data.encode(), content_type="text/csv"),
        },
        secure=True,
    )
    assert response.status_code == 200 and response.context["leave_overrides"] == 1
    assert b"Safe roster note" in response_body(response) and b"Overrides approved leave" in response_body(
        response
    )
    batch = response.context["batch"]
    denied = client.post("/console/admin/imports", {"confirm": batch.pk}, secure=True)
    assert denied.status_code == 200 and b"explicitly confirm" in response_body(denied)
    row.refresh_from_db()
    assert row.source == "leave_approval"
    confirmed = client.post(
        "/console/admin/imports", {"confirm": batch.pk, "confirm_leave_override": "on"}, secure=True
    )
    assert confirmed.status_code == 302
    row.refresh_from_db()
    assert row.source == "bulk_import" and row.planned_hours == 6 and row.leave_request_id == leave.pk


def test_preview_atomic_apply_and_stale_guard(actors):
    engineer, ops = actors["employee"], actors["ops"]
    text = document(
        "schedules",
        {
            "engineer_email": engineer.email,
            "date": "2026-10-29",
            "availability": "annual_leave",
            "planned_hours": "8",
        },
    )
    batch = preview(ops, "schedules", text, "fictional.csv")
    assert batch.rows_ok == 1 and not batch.rows_failed
    assert not ScheduleDay.objects.exists()
    apply(ops, batch.pk)
    row = ScheduleDay.objects.get()
    assert row.availability == "annual_leave" and not row.is_working and row.planned_hours == 0
    assert row.source == "bulk_import"
    with pytest.raises(ValidationError, match="once"):
        apply(ops, batch.pk)
    batch = preview(ops, "schedules", text, "fictional.csv")
    row.version += 1
    row.save()
    with pytest.raises(ValidationError, match="changed"):
        apply(ops, batch.pk)
    assert SecurityEvent.objects.filter(event="import_applied").count() == 1


def test_import_errors_prevent_partial_write_and_detect_duplicates(actors):
    rows = [
        {
            "engineer_email": actors["employee"].email,
            "date": "2026-10-29",
            "availability": "office",
            "planned_hours": "8",
        }
    ]
    batch = preview(actors["ops"], "schedules", document("schedules", *rows, *rows), "fictional.csv")
    assert batch.rows_ok == 1 and batch.rows_failed == 1 and batch.errors[0]["row"] == 3
    with pytest.raises(ValidationError):
        apply(actors["ops"], batch.pk)
    assert not ScheduleDay.objects.exists()
    for kind, text in [("schedules", "unknown\nvalue"), ("invalid", "date\n2026-10-29")]:
        with pytest.raises(ValidationError):
            preview(actors["ops"], kind, text, "bad.csv")
    with pytest.raises(PermissionDenied):
        preview(actors["manager"], "schedules", document("schedules", *rows), "bad.csv")


def test_all_import_templates_and_preview_pages(actors, signed_client):
    client = signed_client(actors["ops"])
    for kind in COLUMNS:
        response = client.get("/console/admin/imports", {"template": kind}, secure=True)
        assert response.status_code == 200 and response["Content-Type"] == "text/csv"
    assert client.get("/console/admin/imports", secure=True).status_code == 200
    response = signed_client(actors["ops"], reauth=False).get("/console/admin/imports", secure=True)
    assert response.status_code == 302 and response.url.startswith("/accounts/reauthenticate/")
    assert signed_client(actors["manager"]).get("/console/admin/imports", secure=True).status_code == 403
    for tab in ("summary", "logs", "skills", "schedule", "leave", "scorecards", "career", "coaching"):
        assert (
            signed_client(actors["manager"])
            .get(f"/console/engineers/{actors['employee'].pk}", {"tab": tab}, secure=True)
            .status_code
            == 200
        )


def test_import_engineer_holiday_and_quality_validation(actors):
    ops, engineer = actors["ops"], actors["employee"]
    cases = [
        (
            "engineers",
            {
                "full_name": "Fictional imported engineer",
                "email": "import@example.com",
                "team": actors["team"].name,
                "job_role": engineer.job_role.name,
                "work_mode": "office",
                "start_date": "2026-01-01",
                "career_level": "l1",
            },
        ),
        (
            "holidays",
            {"name": "Fictional holiday", "date": "2026-10-29", "office": "Cairo", "half_day": "true"},
        ),
        (
            "quality",
            {
                "engineer_email": engineer.email,
                "month": "2026-10",
                "csat_pct": "95",
                "quality_audit_pct": "92",
                "csat_responses": "12",
                "audits": "3",
            },
        ),
    ]
    for kind, row in cases:
        batch = preview(ops, kind, document(kind, row), "fictional.csv")
        assert not batch.errors, batch.errors
        apply(ops, batch.pk)
    duplicate = preview(ops, "quality", document("quality", cases[-1][1]), "duplicate.csv")
    assert duplicate.rows_failed == 1
    invalid = preview(
        ops,
        "schedules",
        document(
            "schedules",
            {
                "engineer_email": engineer.email,
                "date": "2026-10-29",
                "availability": "office",
                "planned_hours": "8",
                "notes": "customer@example.com",
            },
        ),
        "bad.csv",
    )
    assert invalid.rows_failed == 1


def test_admin_roles_session_revocation_and_invitation_rotation(actors, signed_client):
    client, target = signed_client(actors["ops"]), actors["engineer"]
    response = client.post(
        "/console/admin/users",
        {"action": "roles", "target": target.pk, "roles": ["engineer", "team_manager"]},
        secure=True,
    )
    assert response.status_code == 302
    target.refresh_from_db()
    assert target.groups.filter(name="team_manager").exists() and target.security_version > 0
    response = client.post(
        "/console/admin/users", {"action": "deactivate", "target": actors["ops"].pk}, secure=True
    )
    assert response.status_code == 403
    first, first_token = issue_invitation("invited@example.com", ["engineer"], actors["ops"])
    second, token = issue_invitation("invited@example.com", ["engineer"], actors["ops"])
    first.refresh_from_db()
    assert first.revoked_at and first.token_hash == token_hash(first_token)
    assert (
        second.token_hash == token_hash(token)
        and Invitation.objects.filter(revoked_at__isnull=True).count() == 1
    )
    response = client.post(
        "/console/admin/users", {"action": "revoke_invitation", "target": second.pk}, secure=True
    )
    assert response.status_code == 302
    second.refresh_from_db()
    assert second.revoked_at


def test_schedule_audit_and_derived_status(actors):
    row = ScheduleDay(
        engineer=actors["employee"], date=date(2026, 10, 29), availability="off", planned_hours=8
    )
    row.full_clean()
    row.save()
    assert not row.is_working and row.planned_hours == 0
    from django.apps import apps

    assert apps.get_model("schedule", "ScheduleDayEvent").objects.filter(pgh_obj_id=row.pk).exists()
