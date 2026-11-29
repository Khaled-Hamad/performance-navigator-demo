from datetime import date
from decimal import Decimal

import pytest
import time_machine
from django.db import connection
from django.test.utils import CaptureQueriesContext

from teamscorecard.org.models import PublicHoliday, ShiftTemplate
from teamscorecard.rules.repository import Repository
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from tests.http import response_body

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_leave_calendar_and_own_next_fourteen_days(actors, signed_client):
    person = actors["employee"]
    person.default_shift = ShiftTemplate.objects.create(
        name="Portal day", start="09:00", end="17:00", hours=8
    )
    person.save()
    PublicHoliday.objects.create(name="Fictional holiday", date=date(2026, 11, 1), office="Cairo")
    ScheduleDay.objects.create(
        engineer=person,
        date=date(2026, 10, 30),
        availability="remote",
        planned_hours=Decimal(4),
    )
    LeaveRequest.objects.create(
        engineer=person,
        leave_type="annual",
        start_date=date(2026, 11, 2),
        end_date=date(2026, 11, 3),
        status="requested",
    )
    LeaveRequest.objects.create(
        engineer=actors["outsider"],
        leave_type="sick",
        start_date=date(2026, 11, 4),
        end_date=date(2026, 11, 4),
    )
    client = signed_client(actors["engineer"])
    response = client.get("/my/leave", {"month": "2026-11-01"}, secure=True)
    assert response.status_code == 200
    assert response.context["calendar"]["month"] == date(2026, 11, 1)
    schedule = response.context["schedule"]
    assert len(schedule) == 14 and schedule[0]["date"] == date(2026, 10, 29)
    assert schedule[1]["availability"] == "remote" and schedule[1]["planned_hours"] == 4
    assert schedule[3]["availability"] == "public_holiday" and schedule[3]["planned_hours"] == 0
    assert b"Portal day" in response_body(response) and b"Africa/Cairo" in response_body(response)
    assert actors["outsider"].full_name.encode() not in response_body(response)
    assert b'data-leave-date="2026-11-02"' in response_body(response)
    for bad in ("invalid", "2025-09-01", "2027-11-01"):
        assert client.get("/my/leave", {"month": bad}, secure=True).status_code == 400
    repo = Repository([person], date(2026, 10, 29), date(2026, 11, 12), schedule_only=True)
    with pytest.raises(ValueError):
        repo.schedule_metadata(actors["outsider"].pk)


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_log_navigation_read_only_boundaries_and_no_future_links(actors, signed_client):
    client = signed_client(actors["engineer"])
    response = client.get("/my/log", secure=True)
    assert response.status_code == 200
    assert response.context["navigation"]["previous"] == date(2026, 10, 28)
    assert response.context["navigation"]["next"] is None
    assert b'href="/my/log?date=2026-10-30"' not in response_body(response)
    oldest = client.get("/my/log?date=2026-10-22", secure=True)
    assert oldest.context["navigation"]["previous"] is None
    for day in ("2026-10-21", "2026-10-30"):
        response = client.get("/my/log", {"date": day}, secure=True)
        assert response.status_code == 200 and response.context["read_only"]
        assert b"outside the editing window" in response_body(response)


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_team_schedule_roster_navigation_native_boundaries_and_masking(actors, signed_client):
    day = date(2026, 10, 29)
    ScheduleDay.objects.create(
        engineer=actors["peer_profile"], date=day, availability="sick_leave", notes="Private note"
    )
    ScheduleDay.objects.create(engineer=actors["employee"], date=day, availability="office", planned_hours=8)
    ScheduleDay.objects.create(
        engineer=actors["manager_profile"], date=day, availability="remote", planned_hours=8
    )
    client = signed_client(actors["engineer"])
    with CaptureQueriesContext(connection) as queries:
        response = client.get("/team/schedule", {"date": day, "day": day}, secure=True)
    assert response.status_code == 200 and response.context["selected_day"] == day
    assert response.context["roster"]["away"][0]["availability"] == "Away"
    body = response_body(response)
    assert b"Private note" not in body and b"Sick leave" not in body
    assert b"Next two weeks" in body
    grid = body.split(b'<table class="schedule">', 1)[1].split(b"</table>", 1)[0]
    for code, label in ((b"O", b"Office"), (b"R", b"Remote"), (b"NA", b"Not scheduled")):
        assert b">" + code + b"</strong> " + label in grid
    assert any("CASE WHEN" in query["sql"] for query in queries)
    for bad in ("invalid", "2026-12-01"):
        assert client.get("/team/schedule", {"date": day, "day": bad}, secure=True).status_code == 400
    selected = client.get("/team/schedule", {"team": actors["other_team"].pk, "date": day}, secure=True)
    assert selected.context["window"]["start"] == date(2026, 10, 26)
    assert f"team={actors['other_team'].pk}".encode() in response_body(selected)
