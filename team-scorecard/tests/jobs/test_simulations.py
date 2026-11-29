import smtplib
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.core import mail

from teamscorecard.core.models import AppSetting
from teamscorecard.daylog.models import DailyLog
from teamscorecard.jobs.models import JobRun, JobSetting
from teamscorecard.jobs.tasks import run_job, tick_at
from teamscorecard.notify.models import Delivery, Notification, ReminderLog
from teamscorecard.notify.services import deliver_intent, notify
from teamscorecard.org.models import PublicHoliday

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("channel", ["email", "push"])
@pytest.mark.parametrize(
    ("zone", "first", "second"),
    [
        ("Africa/Cairo", "2026-10-29T20:30:00+00:00", "2026-10-29T21:30:00+00:00"),
        ("Europe/Dublin", "2026-10-25T00:30:00+00:00", "2026-10-25T01:30:00+00:00"),
    ],
)
def test_folded_local_reminder_slots_and_notifications_are_unique(actors, zone, first, second, channel):
    team = actors["team"]
    first, second = datetime.fromisoformat(first), datetime.fromisoformat(second)
    local_first, local_second = first.astimezone(ZoneInfo(zone)), second.astimezone(ZoneInfo(zone))
    assert local_first.replace(tzinfo=None) == local_second.replace(tzinfo=None)
    assert (local_first.fold, local_second.fold) == (0, 1)
    team.time_zone = zone
    team.reminder_time = time(local_first.hour, local_first.minute)
    team.reminder_channel = channel
    team.save()
    JobSetting.objects.create(job_code="F2", enabled=True)
    with time_machine.travel(first, tick=False):
        tick_at(first)
        run = JobRun.objects.get(team=team, job_code="F2")
        assert run.status == "queued" and run.run_date == local_first.date() and run.slot == "daily"
        run_job(run.pk)
    with time_machine.travel(second, tick=False):
        tick_at(second)
        run_job(run.pk)
    assert JobRun.objects.filter(team=team, job_code="F2").count() == 1
    recipients = {actors["engineer"].pk, actors["peer"].pk, actors["manager"].pk}
    notices = Notification.objects.filter(kind="N1", user_id__in=recipients)
    assert notices.count() == 3 and set(notices.values_list("user_id", flat=True)) == recipients
    assert Delivery.objects.filter(notification__user_id__in=recipients).count() == 3


@pytest.mark.parametrize("snapshot_ready", [True, False])
@pytest.mark.parametrize(
    ("zone", "week", "days", "holiday", "working"),
    [
        ("Africa/Cairo", "sun_thu", [], 18, 19),
        ("Europe/Dublin", "mon_fri", [], 19, 20),
        ("Africa/Cairo", "custom", [2, 3, 4, 5, 6], 20, 21),
    ],
)
def test_holiday_shifted_weekly_jobs_wait_for_f5_or_report_noon_fallback(
    actors, zone, week, days, holiday, working, snapshot_ready
):
    team = actors["team"]
    team.time_zone, team.work_week, team.working_days = zone, week, days
    team.save()
    PublicHoliday.objects.create(
        name="Shifted first working day", office=team.office, date=date(2026, 10, holiday)
    )
    for code in ("F5", "F6", "F10"):
        JobSetting.objects.create(job_code=code, enabled=True, params={"time": "09:00"})
    closed = datetime(2026, 10, holiday, 10, tzinfo=ZoneInfo(zone)).astimezone(UTC)
    tick_at(closed)
    assert not JobRun.objects.filter(team=team).exists()
    morning = datetime(2026, 10, working, 9, 30, tzinfo=ZoneInfo(zone)).astimezone(UTC)
    with time_machine.travel(morning, tick=False):
        tick_at(morning)
        first = JobRun.objects.get(team=team, job_code="F5")
        assert not JobRun.objects.filter(team=team, job_code__in=("F6", "F10")).exists()
        if snapshot_ready:
            assert run_job(first.pk)["snapshots"] == 3
        else:
            with pytest.raises(RuntimeError, match="Simulated"):
                run_job(first.pk, simulate_failure=True)
        tick_at(morning)
        assert JobRun.objects.filter(team=team, job_code__in=("F6", "F10")).count() == (
            2 if snapshot_ready else 0
        )
    noon = datetime(2026, 10, working, 12, tzinfo=ZoneInfo(zone)).astimezone(UTC)
    with time_machine.travel(noon, tick=False):
        tick_at(noon)
        tick_at(noon)
        assert JobRun.objects.filter(team=team, job_code__in=("F5", "F6", "F10")).count() == 3
        digest = run_job(JobRun.objects.get(team=team, job_code="F6").pk)
        assert digest["queued"] == 1
        outcome = run_job(JobRun.objects.get(team=team, job_code="F10").pk)
        assert outcome["scorecards_missing"] == (0 if snapshot_ready else 3)
        assert outcome["note"] == ("" if snapshot_ready else "No scorecards for last week yet")
        content = Notification.objects.get(kind="N4", user=actors["manager"]).content["sections"][0]
        assert len(content["rows"]) == (3 if snapshot_ready else 0)
        if not snapshot_ready:
            assert content["empty"] == "No scorecards for last week yet"
            assert not Notification.objects.filter(kind="N8").exists()


@time_machine.travel("2026-10-29 04:00:00+00:00", tick=False)
def test_f1_tick_idempotent_and_holiday_skip(actors):
    JobSetting.objects.create(job_code="F1", enabled=True, params={"time": "07:00"})
    # Cairo is still UTC+3 before the evening clock fold.
    now = datetime(2026, 10, 29, 4, tzinfo=UTC)
    tick_at(now)
    tick_at(now)
    runs = list(JobRun.objects.filter(team=actors["team"]))
    assert len(runs) == 1
    result = run_job(runs[0].pk)
    assert result["engineers"] == 3
    assert DailyLog.objects.filter(engineer__team=actors["team"], status="draft").count() == 3
    run_job(runs[0].pk)
    assert DailyLog.objects.filter(engineer__team=actors["team"]).count() == 3
    PublicHoliday.objects.create(name="Fictional holiday", office=" Cairo ", date=date(2026, 11, 1))
    tick_at(datetime(2026, 11, 1, 5, tzinfo=UTC))
    assert not JobRun.objects.filter(run_date=date(2026, 11, 1), team=actors["team"]).exists()
    assert AppSetting.objects.filter(key="worker_heartbeat").exists()


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_daily_outbox_retry_fallback_and_idempotency(actors, monkeypatch):
    engineer = actors["employee"]
    first = notify(engineer.user, "N1", "Log today", "Planned today: 8 h", "/my/log", engineer, "push")
    second = notify(engineer.user, "N1", "Log today", "Planned today: 8 h", "/my/log", engineer, "push")
    assert first["result"] == "queued" and second["result"] == "queued"
    assert Delivery.objects.count() == 1
    row = Delivery.objects.get()
    monkeypatch.setattr("teamscorecard.notify.services.push_message", lambda *args: False)

    def fail(*args, **kwargs):
        raise smtplib.SMTPException("Simulated outage")

    monkeypatch.setattr("teamscorecard.notify.services.email_message", fail)
    with pytest.raises(smtplib.SMTPException):
        deliver_intent(row.pk)
    row.refresh_from_db()
    assert row.status == "retry" and row.attempts == 1
    assert ReminderLog.objects.get(channel="email").result == "failed"
    monkeypatch.undo()
    deliver_intent(row.pk)
    deliver_intent(row.pk)
    row.refresh_from_db()
    assert row.status == "sent" and row.attempts == 2
    assert len(mail.outbox) == 1
    assert ReminderLog.objects.get(channel="email").result == "sent"
    assert not ReminderLog.objects.filter(channel="claim").exists()


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
@pytest.mark.parametrize("code", ["F2", "F3", "F4", "F5", "F6", "F8", "F9", "F10"])
def test_job_execution_paths(actors, code):
    run = JobRun.objects.create(
        job_code=code, team=actors["team"], run_date=date(2026, 10, 29), slot="manual"
    )
    result = run_job(run.pk)
    run.refresh_from_db()
    assert run.status == "succeeded"
    assert isinstance(result, dict)


def test_failure_marks_run_and_alerts_ops(actors, settings):
    settings.OPS_MAILBOX = "ops@example.com"
    run = JobRun.objects.create(
        job_code="F2", team=actors["team"], run_date=date(2026, 10, 29), slot="forced"
    )
    with pytest.raises(RuntimeError, match="Simulated"):
        run_job(run.pk, simulate_failure=True)
    run.refresh_from_db()
    assert run.status == "failed" and run.error_id and run.finished_at
    assert "Error ID" in mail.outbox[0].body
    assert actors["employee"].email not in mail.outbox[0].body
