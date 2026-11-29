from datetime import date

import pytest
import time_machine
from django.core import mail

from teamscorecard.core.models import AppSetting
from teamscorecard.jobs.models import JobRun
from teamscorecard.jobs.tasks import run_job
from teamscorecard.notify.models import Delivery, Notification
from teamscorecard.notify.services import deliver_intent
from teamscorecard.org.models import KpiTarget, Skill, SkillArea
from teamscorecard.schedule.services import decide_leave, request_leave
from teamscorecard.scorecards.services import snapshot
from teamscorecard.skills.models import SkillRating

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-11-01 12:00:00+00:00", tick=False)
def test_f10_resolves_overlapping_targets_full_streak_depth_and_reports_missing_week(actors):
    from decimal import Decimal

    from teamscorecard.scorecards.models import WeeklyScorecard

    person = actors["employee"]
    AppSetting.objects.create(key="ALERT_LOW_UTIL_WEEKS", value=4)
    for week in (25, 18, 11, 4):
        card = snapshot([person], date(2026, 10, week))[0]
        card.utilization_pct, card.compliance_pct, card.backlog_end = Decimal(49), Decimal(100), 0
        card.save()
    future = snapshot([person], date(2026, 11, 1))[0]
    future.utilization_pct = Decimal(99)
    future.save()
    snapshot([actors["peer_profile"]], date(2026, 10, 18))
    for name, red in (("First threshold", 20), ("Second threshold", 80)):
        KpiTarget.objects.create(
            name=name,
            kpi="utilization",
            scope="team",
            team=actors["team"],
            target=90,
            amber=85,
            red=red,
            direction="higher_is_better",
        )
    run = JobRun.objects.create(
        job_code="F10", team=actors["team"], run_date=date(2026, 11, 1), slot="fixture"
    )
    result = run_job(run.pk)
    assert result["queued"] == 1 and result["scorecards_missing"] == 2
    assert result["note"] == "No scorecards for last week yet"
    notice = Notification.objects.get(kind="N8")
    assert "4 weeks" in notice.body and person.full_name in notice.body
    assert actors["peer_profile"].full_name not in notice.body
    assert WeeklyScorecard.objects.filter(engineer=person).count() == 5
    assert run_job(run.pk) == result and Notification.objects.filter(kind="N8").count() == 1


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_manager_digest_has_snapshot_tables_staffing_leave_and_skill_gaps(actors):
    engineer = actors["employee"]
    snapshot([engineer], date(2026, 10, 25))
    leave = request_leave(
        actors["peer"], actors["peer_profile"], "sick", date(2026, 11, 2), date(2026, 11, 2)
    )
    decide_leave(actors["manager"], leave.pk, "approve", leave.version)
    skill = Skill.objects.create(
        name="Fictional depth", area=SkillArea.objects.create(name="Fictional area"), min_coverage=2
    )
    SkillRating.objects.create(
        engineer=engineer, skill=skill, self_level=4, validated_level=3, assessed_on=date(2026, 10, 29)
    )
    run = JobRun.objects.create(
        job_code="F6", team=actors["team"], run_date=date(2026, 11, 1), slot="fixture"
    )
    assert run_job(run.pk)["queued"] == 1
    notification = Notification.objects.get(kind="N4")
    sections = notification.content["sections"]
    assert len(sections) == 4 and sections[0]["rows"][0][1] == "0.0%"
    assert sections[0]["rows"][0][3] == "0"
    assert sections[1]["rows"][0][0] == actors["peer_profile"].full_name
    assert sections[2]["rows"] and sections[3]["rows"][0][3] == "Yes"
    assert str(actors["team"].pk) in notification.content["links"][1]["path"]
    deliver_intent(Delivery.objects.get(notification=notification).pk)
    message = mail.outbox[-1]
    assert "<table>" in message.alternatives[0].content and "0.0%" in message.body
    assert actors["team"].name in message.body and "never as the only basis" in message.body
    assert run_job(run.pk)["queued"] == 1 and Notification.objects.filter(kind="N4").count() == 1


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_weekly_summary_schedule_and_pending_validation_content(actors):
    for code, slot in (("F4", "fixture"), ("F8", "fixture"), ("F9", "managers")):
        run = JobRun.objects.create(
            job_code=code, team=actors["team"], run_date=date(2026, 10, 29), slot=slot
        )
        run_job(run.pk)
    weekly = Notification.objects.filter(kind="N3", user=actors["engineer"]).get()
    assert "Days submitted" in weekly.body and weekly.content["sections"][0]["title"] == "Hours by category"
    schedule = Notification.objects.get(kind="N7", user=actors["engineer"])
    assert len(schedule.body.splitlines()) == 7 and "Weekend / Off" in schedule.body
    pending = Notification.objects.get(kind="N6", user=actors["manager"])
    assert pending.content["sections"][0]["empty"] == "No ratings waiting for validation."
