from datetime import date

import pytest
import time_machine

from teamscorecard.rules.repository import Repository
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from tests.http import response_body

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_schedule_dashboard_filters_staffing_masked_leave_and_all_exports(actors, signed_client):
    day = date(2026, 10, 29)
    ScheduleDay.objects.create(
        engineer=actors["employee"],
        date=day,
        availability="remote",
    )
    ScheduleDay.objects.create(
        engineer=actors["peer_profile"],
        date=day,
        availability="sick_leave",
    )
    upcoming = LeaveRequest.objects.create(
        engineer=actors["peer_profile"],
        leave_type="sick",
        start_date=date(2026, 11, 28),
        end_date=date(2026, 11, 29),
        working_days=1,
    )
    LeaveRequest.objects.create(
        engineer=actors["outsider"],
        leave_type="annual",
        start_date=upcoming.start_date,
        end_date=upcoming.end_date,
        working_days=1,
    )
    params = {"start": day, "end": day, "team": actors["team"].pk}
    client = signed_client(actors["manager"])
    response = client.get("/analytics/schedule", params, secure=True)
    assert response.status_code == 200
    assert (
        str(response.context["average_availability"]) == "66.666667"
        and response.context["days_below_minimum"] == 1
    )
    assert len(response.context["schedule_matrix"]) == 3
    assert response.context["filters"]["start"].value() == str(day)
    assert (
        len(response.context["upcoming_leave"]) == 1
        and response.context["upcoming_leave"][0].leave_type == "sick"
    )
    assert actors["outsider"].full_name.encode() not in response_body(response)
    assert b'data-chart="schedule-staffing"' in response_body(response)
    assert b"66.7%" in response_body(response)
    filtered = client.get("/analytics/schedule", {**params, "availability": "away"}, secure=True)
    assert len(filtered.context["schedule_matrix"]) == 1
    assert filtered.context["average_availability"] == response.context["average_availability"]
    assert filtered.context["upcoming_leave"] == response.context["upcoming_leave"]
    for table in ("summary", "matrix", "staffing", "leave"):
        export = client.get("/analytics/schedule", {**params, "table": table, "format": "csv"}, secure=True)
        assert export.status_code == 200 and actors["outsider"].full_name.encode() not in response_body(
            export
        )
    for extra in (
        {"table": "invalid", "format": "csv"},
        {"start": "invalid"},
        {"start": "2026-09-01"},
        {"end": "2026-11-10"},
        {"start": "2026-10-30"},
        {"availability": "invalid"},
        {"team": actors["other_team"].pk},
        {"date": "invalid"},
    ):
        assert client.get("/analytics/schedule", {**params, **extra}, secure=True).status_code == 400
    leader = signed_client(actors["leadership"])
    public = leader.get("/analytics/schedule", params, secure=True)
    assert b"sick_leave" not in response_body(public) and b">Sick<" not in response_body(public)
    assert public.context["upcoming_leave"][0].leave_type == "Away"
    repo = Repository([actors["peer_profile"]], day, day, schedule_only=True, viewer=actors["leadership"])
    assert repo.upcoming_leave(actors["leadership"], day)[0].leave_type == "Away"
    for table in ("matrix", "leave"):
        export = leader.get("/analytics/schedule", {**params, "format": "csv", "table": table}, secure=True)
        assert b"sick" not in response_body(export) and b"Away" in response_body(export)
    assert signed_client(actors["engineer"]).get("/analytics/schedule", secure=True).status_code == 403
    ops = signed_client(actors["ops"]).get("/analytics/schedule", params, secure=True)
    assert ops.context["upcoming_leave"][0].leave_type == "sick"
    actors["peer_profile"].is_active = False
    actors["peer_profile"].left_on = day
    actors["peer_profile"].save()
    current = client.get("/analytics/schedule", params, secure=True)
    historical = client.get("/analytics/schedule", {**params, "include_left": "1"}, secure=True)
    assert len(current.context["schedule_matrix"]) == 2 and len(historical.context["schedule_matrix"]) == 3
    assert str(historical.context["average_availability"]) == "66.666667"
