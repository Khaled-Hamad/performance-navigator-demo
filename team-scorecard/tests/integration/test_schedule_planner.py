from datetime import date
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest
import time_machine
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection
from django.test.utils import CaptureQueriesContext

from teamscorecard.jobs.models import JobRun
from teamscorecard.org.models import PublicHoliday, SupportTeam
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from teamscorecard.schedule.services import fill_week
from tests.http import response_body

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_fill_week_preserves_rows_uses_holidays_defaults_and_team_scope(actors):
    person, team = actors["employee"], actors["team"]
    manual = ScheduleDay.objects.create(
        engineer=person, date=date(2026, 10, 27), availability="remote", planned_hours=3, notes="Preserve me"
    )
    leave = LeaveRequest.objects.create(
        engineer=person,
        leave_type="annual",
        status="approved",
        start_date=date(2026, 10, 28),
        end_date=date(2026, 10, 28),
    )
    approved = ScheduleDay.objects.create(
        engineer=person,
        date=leave.start_date,
        availability="annual_leave",
        source="leave_approval",
        leave_request=leave,
    )
    PublicHoliday.objects.create(name="Planner holiday", date=date(2026, 10, 29), office=team.office)
    remote = actors["peer_profile"]
    remote.work_mode, remote.capacity_hours = "remote", Decimal(6)
    remote.save()
    result = fill_week(actors["manager"], team, date(2026, 10, 29))
    assert result == {"created": 19, "preserved": 2}
    manual.refresh_from_db()
    approved.refresh_from_db()
    assert manual.planned_hours == 3 and manual.notes == "Preserve me" and manual.source == "manual"
    assert approved.source == "leave_approval" and approved.leave_request_id == leave.pk
    holiday = ScheduleDay.objects.get(engineer=person, date=date(2026, 10, 29))
    assert holiday.source == "holiday_calendar" and holiday.planned_hours == 0
    assert ScheduleDay.objects.get(engineer=person, date=date(2026, 10, 30)).availability == "off"
    assert ScheduleDay.objects.get(engineer=remote, date=date(2026, 10, 25)).planned_hours == 6
    assert ScheduleDay.objects.get(engineer=remote, date=date(2026, 10, 25)).availability == "remote"
    assert not ScheduleDay.objects.filter(engineer=actors["outsider"]).exists()
    assert fill_week(actors["manager"], team, date(2026, 10, 29)) == {"created": 0, "preserved": 21}
    with pytest.raises(PermissionDenied):
        fill_week(actors["manager"], actors["other_team"], date(2026, 10, 29))
    with pytest.raises(PermissionDenied):
        fill_week(actors["engineer"], team, date(2026, 10, 29))
    empty = SupportTeam.objects.create(name="Empty planner team", office="Dublin", time_zone="Europe/Dublin")
    with pytest.raises(ValidationError, match="no active engineers"):
        fill_week(actors["ops"], empty, date(2026, 10, 29))


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_planner_grid_views_csv_and_publication_results_keep_private_reasons_out_of_leadership(
    actors, signed_client
):
    person = actors["employee"]
    ScheduleDay.objects.create(
        engineer=person,
        date=date(2026, 10, 29),
        availability="sick_leave",
        notes="Private circumstances",
        source="leave_approval",
    )
    JobRun.objects.create(
        job_code="F8",
        team=person.team,
        run_date=date(2026, 10, 25),
        slot="fixture",
        status="succeeded",
        summary={"queued": 3, "skipped": 0, "already_queued": 0},
    )
    leader = signed_client(actors["leadership"])
    with CaptureQueriesContext(connection) as queries:
        response = leader.get("/console/schedule", {"team": person.team_id}, secure=True)
    assert response.status_code == 200 and len(response.context["days"]) == 7
    assert len(response.context["rows"]) == 3
    assert b"Recent publications" in response_body(response) and b"3 queued" in response_body(response)
    assert b"sick_leave" not in response_body(response) and b"Private circumstances" not in response_body(
        response
    )
    assert b'data-hx-target="#planner-editor"' not in response_body(response)
    schedule_queries = [
        row["sql"]
        for row in queries
        if row["sql"].startswith("SELECT") and 'FROM "schedule_scheduleday"' in row["sql"]
    ]
    assert len(schedule_queries) == 2
    assert all('"schedule_scheduleday"."notes"' not in sql for sql in schedule_queries)
    exported = leader.get("/console/schedule", {"team": person.team_id, "format": "csv"}, secure=True)
    assert b"Away" in response_body(exported) and b"Sick" not in response_body(exported)
    assert b"Notes" not in response_body(exported) and b"Private" not in response_body(exported)
    for view, length in (("today", 1), ("next", 7), ("fortnight", 14), ("away", 14)):
        page = leader.get("/console/schedule", {"team": person.team_id, "view": view}, secure=True)
        assert page.status_code == 200 and len(page.context["days"]) == length
        if view == "away":
            assert len(page.context["rows"]) == 1
    assert leader.get("/console/schedule", {"view": "unknown"}, secure=True).status_code == 400
    assert leader.get("/console/schedule", {"date": "2099-01-01"}, secure=True).status_code == 400
    assert leader.post("/console/schedule", {"action": "fill"}, secure=True).status_code == 403
    assert (
        signed_client(actors["manager"])
        .get("/console/schedule", {"team": actors["other_team"].pk}, secure=True)
        .status_code
        == 400
    )


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_cell_editor_warns_for_leave_and_returns_to_validated_planner_filters(actors, signed_client):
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
    client = signed_client(actors["manager"])
    params = (
        f"engineer={person.pk}&date=2026-10-29&origin=planner&team={person.team_id}"
        "&view=fortnight&anchor=2026-10-28"
    )
    path = "/console/calendar/cell?" + params
    page = client.get(path, secure=True)
    assert page.status_code == 200 and b"Approved leave day: confirm before changing" in response_body(page)
    assert b'id="schedule-cell-form"' in response_body(
        page
    ) and b'action="/console/calendar/cell?' in response_body(page)
    values = {
        "version_token": row.version,
        "availability": "remote",
        "planned_hours": "6",
        "notes": "Handover",
    }
    denied = client.post(path, values, secure=True)
    assert denied.status_code == 200 and b"Confirm the override" in response_body(denied)
    row.refresh_from_db()
    assert row.source == "leave_approval"
    saved = client.post(path, {**values, "confirm_leave_override": "on"}, secure=True)
    assert saved.status_code == 302 and urlsplit(saved.url).path == "/console/schedule"
    query = parse_qs(urlsplit(saved.url).query)
    assert query["view"] == ["fortnight"] and query["date"] == ["2026-10-28"]
    row.refresh_from_db()
    assert row.source == "manual" and row.planned_hours == 6
    assert client.get(path.replace("view=fortnight", "view=invalid"), secure=True).status_code == 400
    assert (
        client.get(path.replace(str(person.team_id), str(actors["other_team"].pk)), secure=True).status_code
        == 400
    )
    fresh = client.get(path.replace("date=2026-10-29", "date=2026-10-27"), secure=True)
    assert fresh.context["form"].initial["planned_hours"] == 8
    result = client.post(
        "/console/schedule",
        {"team": person.team_id, "date": "2026-10-29", "action": "fill"},
        secure=True,
    )
    assert result.status_code == 302 and "team=" in result.url and "date=2026-10-25" in result.url
    invalid = client.post(
        "/console/schedule", {"team": person.team_id, "date": "2099-01-01", "action": "fill"}, secure=True
    )
    assert invalid.status_code == 200 and invalid.context["form"].errors
