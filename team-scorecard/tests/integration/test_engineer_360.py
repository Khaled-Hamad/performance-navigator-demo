import re
from datetime import date, timedelta
from html import unescape
from urllib.parse import parse_qs, urlsplit

import pytest
import time_machine
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from teamscorecard.daylog.models import DailyLog
from teamscorecard.org.models import Skill, SkillArea
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from teamscorecard.scorecards.models import QualityScore, WeeklyScorecard
from teamscorecard.skills.models import SkillRating
from tests.http import response_body

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_summary_has_four_snapshots_open_items_schedule_and_ops_only_mfa(actors, signed_client):
    person = actors["employee"]
    for offset in range(5):
        start = date(2026, 10, 18) - timedelta(days=7 * offset)
        WeeklyScorecard.objects.create(
            engineer=person,
            week_start=start,
            week_end=start + timedelta(days=6),
            overall_status="watch",
            engine_version="fixture",
            computed_at=timezone.now(),
        )
    DailyLog.objects.create(engineer=person, log_date=date(2026, 10, 28), status="returned")
    LeaveRequest.objects.create(
        engineer=person, leave_type="annual", start_date=date(2026, 11, 1), end_date=date(2026, 11, 1)
    )
    skill = Skill.objects.create(name="360 fixture", area=SkillArea.objects.create(name="360 area"))
    SkillRating.objects.create(
        engineer=person,
        skill=skill,
        self_level=4,
        validated_level=1,
        assessed_on=date(2026, 10, 29),
        validated_on=date(2026, 10, 1),
    )
    path = f"/console/engineers/{person.pk}"
    response = signed_client(actors["manager"]).get(path, secure=True)
    assert response.status_code == 200 and len(response.context["recent_snapshots"]) == 4
    assert len(response.context["schedule"]) == 14
    assert {row["key"]: row["count"] for row in response.context["open_items"]} == {
        "logs": 1,
        "leave": 1,
        "skills": 1,
    }
    assert b"Authenticator status" not in response_body(response)
    ops = signed_client(actors["ops"]).get(path, secure=True)
    assert b"Authenticator status" in response_body(ops) and person.user.email.encode() in response_body(ops)
    assert (
        signed_client(actors["manager"])
        .get(f"/console/engineers/{actors['outsider'].pk}", secure=True)
        .status_code
        == 404
    )


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_schedule_tab_and_p2_share_masked_table_and_quality_tab_has_real_records(actors, signed_client):
    person = actors["employee"]
    ScheduleDay.objects.create(
        engineer=person, date=date(2026, 10, 29), availability="sick_leave", notes="Private circumstances"
    )
    quality = QualityScore.objects.create(engineer=person, month=date(2026, 10, 1), csat_pct=95)
    leader = signed_client(actors["leadership"])
    with CaptureQueriesContext(connection) as queries:
        response = leader.get(f"/console/engineers/{person.pk}?tab=schedule", secure=True)
    assert response.status_code == 200 and len(response.context["schedule"]) == 14
    assert response.context["schedule"][0]["availability"] == "Away"
    assert b"Sick leave" not in response_body(response) and b"Private circumstances" not in response_body(
        response
    )
    schedule_queries = [
        row["sql"]
        for row in queries
        if row["sql"].startswith("SELECT") and 'FROM "schedule_scheduleday"' in row["sql"]
    ]
    assert schedule_queries and any("CASE WHEN" in sql for sql in schedule_queries)
    assert all('"schedule_scheduleday"."notes"' not in sql for sql in schedule_queries)
    p2 = leader.get(f"/analytics/engineer/{person.pk}", secure=True)
    assert p2.context["schedule"] == response.context["schedule"]
    assert b"Next 14 days" in response_body(p2)
    scorecards = leader.get(f"/console/engineers/{person.pk}?tab=scorecards", secure=True)
    assert scorecards.context["quality_rows"][0].pk == quality.pk
    assert b"95.0%" in response_body(scorecards)
    assert leader.get(f"/console/engineers/{person.pk}?tab=coaching", secure=True).status_code == 403


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_p8_has_scoped_selection_identity_and_preserves_filters_across_period_navigation(
    actors, signed_client
):
    person = actors["employee"]
    client = signed_client(actors["manager"])
    response = client.get(
        "/analytics/engineer-360",
        {"engineer": person.pk, "team": person.team_id, "calendar": "analytics", "date": "2026-10-18"},
        secure=True,
    )
    assert response.status_code == 200
    assert response.context["title"] == f"Engineer 360 - {person.full_name}"
    selection = response.context["analytics_selection"]
    assert person.pk in selection.fields["engineer"].queryset.values_list("pk", flat=True)
    assert actors["outsider"].pk not in selection.fields["engineer"].queryset.values_list("pk", flat=True)
    text = response_body(response).decode()
    previous = unescape(re.search(r'id="scorecard-previous"[^>]+href="([^"]+)"', text).group(1))
    query = parse_qs(urlsplit(previous).query)
    assert query["engineer"] == [str(person.pk)] and query["team"] == [str(person.team_id)]
    assert query["calendar"] == ["analytics"] and query["date"] == ["2026-10-11"]
    assert client.get("/analytics/engineer-360" + previous, secure=True).context["engineer"].pk == person.pk
    assert b"Engineer 360 filters" in response_body(response)
    assert (
        client.get("/analytics/engineer-360", {"engineer": actors["outsider"].pk}, secure=True).status_code
        == 400
    )
    own = signed_client(person.user)
    assert own.get("/analytics/engineer-360", secure=True).context["engineer"].pk == person.pk
    assert (
        own.get("/analytics/engineer-360", {"engineer": actors["peer_profile"].pk}, secure=True).status_code
        == 400
    )
