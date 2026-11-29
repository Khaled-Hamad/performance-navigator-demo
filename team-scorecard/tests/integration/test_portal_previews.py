from datetime import date

import pytest
import time_machine

from teamscorecard.daylog.models import DailyLog, TimeEntry
from teamscorecard.daylog.services import COUNTERS
from teamscorecard.org.models import PublicHoliday, Skill, SkillArea
from teamscorecard.schedule.models import ScheduleDay
from teamscorecard.skills.models import SkillRating
from tests.http import response_body

pytestmark = pytest.mark.django_db


def day_payload(actors):
    return {
        "date": "2026-10-29",
        "version": 0,
        "intent": "submit",
        **dict.fromkeys(COUNTERS, 0),
        "entries-TOTAL_FORMS": 1,
        "entries-INITIAL_FORMS": 0,
        "entries-MIN_NUM_FORMS": 0,
        "entries-MAX_NUM_FORMS": 100,
        "entries-0-category": actors["category"].pk,
        "entries-0-hours": "8",
        "entries-0-case_number": "2610290040005678",
    }


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_day_preview_uses_shared_validation_and_never_saves_or_crosses_scope(actors, signed_client):
    client = signed_client(actors["engineer"])
    data = day_payload(actors)
    response = client.post("/my/log/preview", data, secure=True)
    assert response.status_code == 200
    assert b'id="total-hours">8.00' in response_body(response)
    assert b'id="utilization">100.0%' in response_body(response)
    assert not DailyLog.objects.exists() and not TimeEntry.objects.exists()
    invalid = {**data, "cases_resolved": 1, "fcr_cases": 2}
    response = client.post("/my/log/preview", invalid, secure=True)
    assert response.status_code == 400
    assert b"first contact cannot exceed" in response_body(response)
    assert client.post("/my/log/preview", {**data, "date": "bad"}, secure=True).status_code == 400
    assert (
        client.post(
            "/my/log/preview", {**data, "preview_engineer": actors["outsider"].pk}, secure=True
        ).status_code
        == 404
    )
    assert not DailyLog.objects.exists() and not TimeEntry.objects.exists()
    reviewer = signed_client(actors["manager"])
    assert (
        reviewer.post(
            "/my/log/preview", {**data, "preview_engineer": actors["employee"].pk}, secure=True
        ).status_code
        == 200
    )
    assert (
        signed_client(actors["leadership"])
        .post("/my/log/preview", {**data, "preview_engineer": actors["employee"].pk}, secure=True)
        .status_code
        == 403
    )
    assert client.post("/my/log", data, secure=True).status_code == 302
    log = DailyLog.objects.get(engineer=actors["employee"])
    assert log.total_hours == 8 and log.utilization_pct == 100


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_leave_preview_respects_team_calendar_holidays_and_schedule_overrides(actors, signed_client):
    client = signed_client(actors["engineer"])
    PublicHoliday.objects.create(name="Preview holiday", date=date(2026, 11, 2), office="Cairo")
    params = {"start_date": "2026-11-01", "end_date": "2026-11-05"}
    response = client.get("/my/leave/preview", params, secure=True)
    assert response.status_code == 200 and b"4 working days" in response_body(response)
    ScheduleDay.objects.create(engineer=actors["employee"], date=date(2026, 11, 2), availability="training")
    response = client.get("/my/leave/preview", params, secure=True)
    assert response.status_code == 200 and b"5 working days" in response_body(response)
    for bad in (
        {"start_date": "invalid", "end_date": "2026-11-05"},
        {"start_date": "2026-11-06", "end_date": "2026-11-01"},
        {"start_date": "1900-01-01", "end_date": "2100-01-01"},
    ):
        assert client.get("/my/leave/preview", bad, secure=True).status_code == 400


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_skills_quarterly_review_banner_and_first_submit_opt_in(actors, signed_client, settings):
    skill = Skill.objects.create(name="Portal fixture", area=SkillArea.objects.create(name="Portal area"))
    row = SkillRating.objects.create(engineer=actors["employee"], skill=skill, assessed_on=date(2026, 9, 30))
    client = signed_client(actors["engineer"])
    response = client.get("/my/skills", secure=True)
    assert b"Quarterly self-review due" in response_body(response)
    row.assessed_on = date(2026, 10, 1)
    row.save()
    assert b"Quarterly self-review due" not in response_body(client.get("/my/skills", secure=True))
    settings.VAPID_PUBLIC_KEY = "fixture-public-key"
    assert b"Turn on notifications on this device" not in response_body(client.get("/my", secure=True))
    response = client.post("/my/log", day_payload(actors), secure=True, follow=True)
    assert response.status_code == 200 and b"Turn on notifications on this device" in response_body(response)
    assert b"Turn on notifications on this device" not in response_body(client.get("/my", secure=True))
