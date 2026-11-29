from datetime import date

import pytest
import time_machine

from teamscorecard.daylog.models import DailyLog, TimeEntry
from teamscorecard.org.models import PublicHoliday
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from tests.http import response_body

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_today_real_lists_hours_scope_counts_and_leadership_masking(actors, signed_client):
    person = actors["employee"]
    log = DailyLog.objects.create(engineer=person, log_date=date(2026, 10, 28), status="submitted")
    TimeEntry.objects.create(
        daily_log=log,
        engineer=person,
        entry_date=log.log_date,
        category=actors["category"],
        hours=8,
        case_number="2610290040005678",
    )
    DailyLog.objects.create(
        engineer=actors["manager_profile"], log_date=date(2026, 10, 28), status="submitted"
    )
    DailyLog.objects.create(engineer=actors["outsider"], log_date=date(2026, 10, 28), status="submitted")
    ScheduleDay.objects.create(
        engineer=person, date=date(2026, 10, 29), availability="sick_leave", notes="Private note"
    )
    LeaveRequest.objects.create(
        engineer=person, leave_type="annual", start_date=date(2026, 11, 1), end_date=date(2026, 11, 1)
    )
    response = signed_client(actors["manager"]).get("/console", secure=True)
    assert response.status_code == 200 and response.context["awaiting"] == 1
    assert response.context["review_count"] == 2
    assert response.context["team_hours"][0]["hours"]["Case work"] == 8
    assert person.full_name.encode() in response_body(response)
    assert actors["outsider"].full_name.encode() not in response_body(response)
    assert (
        signed_client(actors["manager"])
        .get(f"/console?team={actors['other_team'].pk}", secure=True)
        .status_code
        == 400
    )
    leader = signed_client(actors["leadership"]).get(f"/console?team={actors['team'].pk}", secure=True)
    assert (
        leader.status_code == 200
        and b"sick_leave" not in response_body(leader)
        and b"Private note" not in response_body(leader)
    )
    assert {"name": "Away", "value": 1} in leader.context["roster"]["availability"]
    assert b"Open review queue" not in response_body(leader)
    assert signed_client(actors["ops"]).get("/console", secure=True).context["health"]["failures"] == 0


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_home_holiday_off_and_reviewer_counts_are_actionable(actors, signed_client):
    PublicHoliday.objects.create(name="Fictional home holiday", office="Cairo", date=date(2026, 10, 29))
    response = signed_client(actors["engineer"]).get("/my", secure=True)
    assert response.context["today_card"]["label"] == "Public holiday"
    assert b"Fictional home holiday" in response_body(response)
    PublicHoliday.objects.all().delete()
    ScheduleDay.objects.create(engineer=actors["employee"], date=date(2026, 10, 29), availability="off")
    response = signed_client(actors["engineer"]).get("/my", secure=True)
    assert response.context["today_card"]["label"] == "Off"
    DailyLog.objects.create(engineer=actors["employee"], log_date=date(2026, 10, 28), status="submitted")
    response = signed_client(actors["manager"]).get("/my", secure=True)
    assert response.context["review_log_count"] == 1 and response.context["review_leave_count"] == 0
