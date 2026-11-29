from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from teamscorecard.console.resources import RESOURCES
from teamscorecard.schedule.models import ScheduleDay
from tests.http import response_body

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("role", ["engineer", "manager", "leadership", "ops", "plain"])
def test_reference_and_public_directory_reads_do_not_grant_personal_or_write_access(
    actors, signed_client, role
):
    client = signed_client(actors[role])
    assert client.get("/console/config", secure=True).status_code == 200
    for slug, spec in RESOURCES.items():
        if not spec.reference or slug in {"settings", "jobs"}:
            continue
        url = f"/console/config/{slug}"
        response = client.get(url, secure=True)
        assert response.status_code == 200, (role, url)
        if role != "ops":
            assert client.get(url + "?new=1", secure=True).status_code == 403
            assert client.post(url, {"name": "Unauthorized change"}, secure=True).status_code == 403
    for suffix in ("", "?format=csv"):
        with CaptureQueriesContext(connection) as queries:
            response = client.get("/directory" + suffix, secure=True)
        assert response.status_code == 200
        content = response_body(response).decode()
        assert actors["outsider"].full_name in content
        assert actors["outsider"].email not in content
        for query in queries:
            assert '"org_engineer"."email"' not in query["sql"]
            assert '"org_engineer"."capacity_hours"' not in query["sql"]
    assert client.post("/directory", {"full_name": "Tamper"}, secure=True).status_code == 405
    if role in {"engineer", "manager", "plain"}:
        assert client.get(f"/console/engineers/{actors['outsider'].pk}", secure=True).status_code == (
            404 if role == "manager" else 403
        )


def test_read_only_reference_details_do_not_render_account_choices(actors, signed_client):
    response = signed_client(actors["engineer"]).get(
        f"/console/config/teams/{actors['team'].pk}", secure=True
    )
    assert response.status_code == 200
    assert actors["manager"].display_name in response_body(response).decode()
    assert actors["manager"].email not in response_body(response).decode()
    assert actors["other"].email not in response_body(response).decode()
    assert "<select" not in response_body(response).decode()
    assert 'type="submit"' not in response_body(response).decode()


def test_leadership_planner_and_schedule_record_are_read_only_and_masked_in_database(actors, signed_client):
    day = timezone.now().date()
    row = ScheduleDay.objects.create(
        engineer=actors["employee"],
        date=day,
        availability="sick_leave",
        notes="Private absence explanation",
    )
    client = signed_client(actors["leadership"])
    for path in (
        f"/console/schedule?team={actors['team'].pk}&date={day}",
        f"/console/schedule-days/{row.pk}",
        "/console/schedule-days?format=csv",
        f"/team/schedule?team={actors['team'].pk}&date={day}",
    ):
        with CaptureQueriesContext(connection) as queries:
            response = client.get(path, secure=True)
        assert response.status_code == 200, path
        content = response_body(response).decode()
        assert "Away" in content
        assert "sick_leave" not in content and "Private absence explanation" not in content
        for query in queries:
            sql = query["sql"]
            if sql.startswith("SELECT") and '"schedule_scheduleday"' in sql:
                assert '"schedule_scheduleday"."notes"' not in sql
                assert '"schedule_scheduleday"."availability",' not in sql
    assert (
        client.post(
            "/console/schedule",
            {"team": actors["team"].pk, "date": day, "action": "fill"},
            secure=True,
        ).status_code
        == 403
    )
    assert (
        client.post(f"/console/schedule-days/{row.pk}", {"availability": "office"}, secure=True).status_code
        == 403
    )
    row.refresh_from_db()
    assert row.availability == "sick_leave"
    assert client.get("/console/schedule?date=invalid", secure=True).status_code == 400
    assert client.get(f"/console/schedule?date={day + timedelta(days=366)}", secure=True).status_code == 400
