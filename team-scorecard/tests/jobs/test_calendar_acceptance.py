import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Barrier
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.core import mail
from django.core.exceptions import ValidationError
from django.db import close_old_connections, connections

from teamscorecard.accounts.models import User
from teamscorecard.daylog.models import DailyLog
from teamscorecard.jobs.models import JobRun, JobSetting
from teamscorecard.jobs.retention import purge
from teamscorecard.jobs.tasks import leave_approval, run_job, tick_at
from teamscorecard.notify.models import Delivery, Notification, ReminderLog
from teamscorecard.notify.services import deliver_intent
from teamscorecard.org.models import PublicHoliday
from teamscorecard.rules.calendar import dates, is_team_working_day, week_start
from teamscorecard.rules.repository import Repository
from teamscorecard.schedule.models import ScheduleDay
from teamscorecard.schedule.services import decide_leave, request_leave
from teamscorecard.scorecards.models import WeeklyScorecard
from teamscorecard.scorecards.services import snapshot
from tests.acceptance import source_digest
from tests.conftest import EngineerFactory
from tests.http import response_body

pytestmark = pytest.mark.django_db(transaction=True)
CALENDARS = (
    ("Cairo", "Africa/Cairo", "sun_thu", (), date(2026, 10, 18), date(2026, 10, 22)),
    ("Dublin", "Europe/Dublin", "mon_fri", (), date(2026, 10, 19), date(2026, 10, 23)),
    ("Custom", "Europe/Dublin", "custom", (2, 3, 4, 5, 6), date(2026, 10, 20), date(2026, 10, 24)),
)


@pytest.fixture(params=CALENDARS, ids=lambda item: item[0])
def calendar_case(request, actors):
    office, zone, week, working, first, last = request.param
    team = actors["team"]
    team.office, team.time_zone, team.work_week, team.working_days = office, zone, week, list(working)
    team.reminder_time, team.reminder_channel = time(15, 30), "email"
    team.save()
    with time_machine.travel(datetime.combine(first, time(12), ZoneInfo(zone)), tick=False):
        yield team, first, last


@pytest.fixture
def job_inventory(request):
    rows = []
    failures = request.session.testsfailed
    yield rows
    if request.session.testsfailed == failures:
        destination = Path("artifacts") / "job-inventory"
        destination.mkdir(parents=True, exist_ok=True)
        (destination / f"{request.node.name}.json").write_text(
            json.dumps(
                {"test": request.node.nodeid, "source_sha256": source_digest(), "checks": rows}, indent=2
            ),
            encoding="utf-8",
        )


def instant(team, day, at):
    return datetime.combine(day, at, ZoneInfo(team.time_zone)).astimezone(UTC)


def execute(team, code, day, slot="acceptance"):
    return run_job(JobRun.objects.create(job_code=code, team=team, run_date=day, slot=slot).pk)


def record(rows, team, code, control, **outcome):
    rows.append(
        {"calendar": team.work_week, "zone": team.time_zone, "job": code, "control": control, **outcome}
    )


def deliver_all():
    for identity in Delivery.objects.filter(status="queued").values_list("pk", flat=True):
        deliver_intent(identity)


def drain_queue():
    import asyncio

    from procrastinate.contrib.django import app

    async def work():
        async with app.open_async():
            await app.run_worker_async(wait=False, install_signal_handlers=False)

    with app.replace_connector(app.connector.get_worker_connector()):
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(work())


def test_every_job_executes_from_the_real_postgresql_queue(calendar_case, actors, job_inventory):
    from teamscorecard.jobs.tasks import execute as queued_execute

    team, first, _ = calendar_case
    JobSetting.objects.create(job_code="F7", enabled=True)
    leave = request_leave(actors["engineer"], actors["employee"], "annual", first, first)
    runs = []
    for number in range(1, 11):
        code = f"F{number}"
        run = JobRun.objects.create(
            job_code=code, team=team, run_date=first, slot=str(leave.pk) if code == "F7" else "real-queue"
        )
        queued_execute.defer(run_id=str(run.pk))
        queued_execute.defer(run_id=str(run.pk))
        runs.append(run)
    with connections["default"].cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM procrastinate_jobs WHERE task_name=%s AND status='todo'",
            [queued_execute.name],
        )
        assert cursor.fetchone()[0] == 20
    drain_queue()
    for run in runs:
        run.refresh_from_db()
        assert run.status == "succeeded" and run.finished_at
        record(job_inventory, team, run.job_code, "actual queue task; duplicate dispatch", state=run.status)
    assert DailyLog.objects.filter(engineer__team=team, log_date=first).count() == 3
    assert WeeklyScorecard.objects.filter(engineer__team=team).count() == 3
    assert Notification.objects.filter(kind="N7", user__engineer__team=team).count() == 3
    assert Delivery.objects.exists() and not Delivery.objects.exclude(status="sent").exists()


def test_actual_queue_retries_smtp_then_falls_back_without_duplicate_push(
    actors, calendar_case, monkeypatch, job_inventory
):
    import smtplib

    from teamscorecard.notify import services
    from teamscorecard.notify.tasks import DeliveryRetry

    team, first, _ = calendar_case
    team.reminder_channel = "push_email"
    team.save()
    pushed = []
    monkeypatch.setattr(services, "push_message", lambda user, *_: pushed.append(user.pk) or True)
    original = services.email_message

    def fail(*args, **kwargs):
        raise smtplib.SMTPException("Fictional local SMTP outage")

    monkeypatch.setattr(services, "email_message", fail)
    with connections["default"].cursor() as cursor:
        cursor.execute("SELECT statement_timestamp()")
        database_now = cursor.fetchone()[0]
    retry_times = []
    original_strategy = DeliveryRetry.get_retry_decision

    def observe_retry(strategy, **kwargs):
        before = datetime.now(UTC)
        decision = original_strategy(strategy, **kwargs)
        assert 60 <= (decision.retry_at - before).total_seconds() < 81
        retry_times.append(decision.retry_at)
        return decision

    monkeypatch.setattr(DeliveryRetry, "get_retry_decision", observe_retry)
    # PostgreSQL owns queue eligibility; its clock is not changed by time-machine.
    with time_machine.travel(database_now, tick=True):
        execute(team, "F2", first)
        drain_queue()
        assert len(pushed) == 3 and not mail.outbox
        assert Delivery.objects.filter(status="retry", attempts=1).count() == 3
        with connections["default"].cursor() as cursor:
            cursor.execute(
                "SELECT scheduled_at FROM procrastinate_jobs WHERE task_name=%s "
                "AND status='todo' AND attempts=1",
                ["teamscorecard.notify.tasks.deliver"],
            )
            assert sorted(row[0] for row in cursor.fetchall()) == sorted(retry_times)
            cursor.execute(
                "UPDATE procrastinate_jobs SET scheduled_at=statement_timestamp() "
                "WHERE task_name=%s AND status='todo' AND attempts=1",
                ["teamscorecard.notify.tasks.deliver"],
            )
        monkeypatch.setattr(services, "email_message", original)
        drain_queue()
    assert len(pushed) == 3 and len(mail.outbox) == 3
    assert Delivery.objects.filter(status="sent", attempts=2).count() == 3
    assert ReminderLog.objects.filter(engineer__team=team, channel="email", result="sent").count() == 3
    record(
        job_inventory,
        team,
        "F2",
        "actual 60-80s SMTP retry; test advances queue eligibility; successful Push not repeated",
        retries=3,
    )


def test_f1_time_link_schedule_holiday_and_repeated_worker_controls(actors, calendar_case, job_inventory):
    team, first, _ = calendar_case
    JobSetting.objects.create(job_code="F1", enabled=True, params={"time": "07:00"})
    EngineerFactory(user=None, email=None, full_name="Unlinked fixture", team=team)
    ScheduleDay.objects.create(engineer=actors["employee"], date=first, availability="off", planned_hours=0)
    ScheduleDay.objects.create(
        engineer=actors["peer_profile"], date=first, availability="training", planned_hours=4
    )
    tick_at(instant(team, first, time(6, 55)))
    assert not JobRun.objects.filter(team=team).exists()
    tick_at(instant(team, first, time(7)))
    tick_at(instant(team, first, time(7)))
    run = JobRun.objects.get(team=team, job_code="F1")
    run_job(run.pk)
    run_job(run.pk)
    assert set(DailyLog.objects.filter(engineer__team=team).values_list("engineer_id", flat=True)) == {
        actors["peer_profile"].pk,
        actors["manager_profile"].pk,
    }
    assert DailyLog.objects.get(engineer=actors["peer_profile"]).planned_hours == 4
    closed = first + timedelta(days=1)
    PublicHoliday.objects.create(name="Acceptance holiday", date=closed, office=team.office)
    tick_at(instant(team, closed, time(7)))
    assert not JobRun.objects.filter(team=team, run_date=closed).exists()
    record(job_inventory, team, "F1", "07:00; linked; scheduled; repeat; holiday", drafts=2, slots=1)


def test_f2_reminder_window_submission_omission_and_email_fallback(
    actors, calendar_case, monkeypatch, job_inventory
):
    team, first, _ = calendar_case
    team.reminder_channel = "push"
    team.save()
    JobSetting.objects.create(job_code="F2", enabled=True)
    DailyLog.objects.create(engineer=actors["employee"], log_date=first, status="submitted")
    tick_at(instant(team, first, time(15, 25)))
    assert not JobRun.objects.filter(team=team).exists()
    tick_at(instant(team, first, time(15, 30)))
    run = JobRun.objects.get(team=team, job_code="F2")
    with time_machine.travel(instant(team, first, time(15, 30)), tick=False):
        run_job(run.pk)
        tick_at(instant(team, first, time(15, 35)))
        run_job(run.pk)
        monkeypatch.setattr("teamscorecard.notify.services.push_message", lambda *args: False)
        deliver_all()
    notices = Notification.objects.filter(kind="N1", user__engineer__team=team)
    assert set(notices.values_list("user_id", flat=True)) == {actors["peer"].pk, actors["manager"].pk}
    assert len(mail.outbox) == 2
    assert ReminderLog.objects.filter(engineer__team=team, channel="email", result="sent").count() == 2
    assert ReminderLog.objects.filter(engineer__team=team, channel="push", result="failed").count() == 2
    holiday = first + timedelta(days=1)
    PublicHoliday.objects.create(name="Reminder holiday", date=holiday, office=team.office)
    tick_at(instant(team, holiday, time(15, 30)))
    assert not JobRun.objects.filter(team=team, run_date=holiday).exists()
    record(job_inventory, team, "F2", "before time; once/day; final/holiday omitted; push->Email", emails=2)


@pytest.mark.parametrize("channel", ("email", "push", "push_email"))
def test_f2_each_configured_channel_and_successful_delivery_is_idempotent(
    actors, calendar_case, channel, monkeypatch, job_inventory
):
    team, first, _ = calendar_case
    team.reminder_channel = channel
    team.save()
    pushed = []

    def successful_push(user, *_):
        pushed.append(user.pk)
        return True

    monkeypatch.setattr("teamscorecard.notify.services.push_message", successful_push)
    with time_machine.travel(instant(team, first, time(15, 30)), tick=False):
        execute(team, "F2", first)
        deliver_all()
        deliver_all()
    recipients = {actors[key].pk for key in ("engineer", "peer", "manager")}
    assert {row.user_id for row in Notification.objects.filter(kind="N1")} == recipients
    assert set(pushed) == (recipients if channel != "email" else set())
    assert len(pushed) == (3 if channel != "email" else 0)
    assert len(mail.outbox) == (0 if channel == "push" else 3)
    assert Delivery.objects.filter(status="sent").count() == 3
    assert ReminderLog.objects.filter(channel="email", result="sent").count() == len(mail.outbox)
    assert ReminderLog.objects.filter(channel="push", result="sent").count() == len(pushed)
    record(
        job_inventory,
        team,
        "F2",
        "Email/Push/Push+Email success; repeat transport",
        channel=channel,
        emails=len(mail.outbox),
        pushes=len(pushed),
    )


@pytest.mark.parametrize("threshold", (2, 3))
def test_f3_exact_threshold_single_manager_email_and_advisor_cc(
    actors, calendar_case, threshold, job_inventory
):
    team, first, _ = calendar_case
    team.escalation_days, team.technical_advisor = threshold, actors["peer"]
    team.save()
    today = first + timedelta(days=3)
    fact = Repository.team_fact(team)
    working = [
        day
        for day in dates(today - timedelta(days=7), today - timedelta(days=1))
        if is_team_working_day(fact, day)
    ]
    for person in (actors["employee"], actors["peer_profile"], actors["manager_profile"]):
        final = working[:-2] if person == actors["employee"] else working
        for day in final:
            DailyLog.objects.create(engineer=person, log_date=day, status="submitted")
    with time_machine.travel(instant(team, today, time(10)), tick=False):
        execute(team, "F3", today)
        execute(team, "F3", today, "repeat")
        deliver_all()
    manager = Notification.objects.filter(
        kind="N2", user=actors["manager"], title__startswith="Days not submitted"
    )
    assert manager.count() == (1 if threshold == 2 else 0)
    if threshold == 2:
        delivery = Delivery.objects.get(notification=manager.get())
        assert delivery.cc == [actors["peer"].email]
        message = next(item for item in mail.outbox if item.subject.startswith("Days not submitted"))
        assert message.cc == [actors["peer"].email]
        assert actors["employee"].full_name in message.body
        assert actors["outsider"].full_name not in message.body
    record(
        job_inventory,
        team,
        "F3",
        "two missing days; grouped delivery; Cc",
        threshold=threshold,
        manager_emails=manager.count(),
    )


def test_f4_last_working_day_and_idempotent_weekly_message(actors, calendar_case, job_inventory):
    team, _, last = calendar_case
    JobSetting.objects.create(job_code="F4", enabled=True, params={"time": "15:00"})
    tick_at(instant(team, last - timedelta(days=1), time(15)))
    tick_at(instant(team, last, time(14, 55)))
    assert not JobRun.objects.filter(team=team).exists()
    tick_at(instant(team, last, time(15)))
    run_job(JobRun.objects.get(team=team, job_code="F4").pk)
    execute(team, "F4", last, "repeat")
    assert Notification.objects.filter(kind="N3", user__engineer__team=team).count() == 3
    assert "Days submitted" in Notification.objects.get(kind="N3", user=actors["engineer"]).body
    record(
        job_inventory, team, "F4", "last working day; time; repeat", weekday=last.strftime("%A"), messages=3
    )


def test_f5_first_working_day_updates_not_duplicates(calendar_case, job_inventory):
    team, first, _ = calendar_case
    JobSetting.objects.create(job_code="F5", enabled=True, params={"time": "06:00"})
    tick_at(instant(team, first, time(5, 55)))
    assert not JobRun.objects.filter(team=team).exists()
    tick_at(instant(team, first, time(6)))
    run = JobRun.objects.get(team=team, job_code="F5")
    assert run_job(run.pk)["snapshots"] == 3
    previous = week_start(Repository.team_fact(team), first) - timedelta(days=7)
    cards = list(WeeklyScorecard.objects.filter(engineer__team=team, week_start=previous))
    assert len(cards) == 3
    versions = {row.pk: row.version for row in cards}
    run_job(run.pk)
    assert {row.pk: row.version for row in WeeklyScorecard.objects.filter(engineer__team=team)} == versions
    execute(team, "F5", first, "manual-rerun")
    assert WeeklyScorecard.objects.filter(engineer__team=team).count() == 3
    assert all(
        row.version == versions[row.pk] + 1 for row in WeeklyScorecard.objects.filter(engineer__team=team)
    )
    record(
        job_inventory,
        team,
        "F5",
        "first working day; same-run stable; fresh rerun updates",
        weekday=first.strftime("%A"),
        snapshots=3,
    )


def test_f8_requested_week_one_message_per_linked_engineer(actors, calendar_case, job_inventory):
    team, first, _ = calendar_case
    start = week_start(Repository.team_fact(team), first)
    EngineerFactory(user=None, email=None, full_name="Unlinked publish fixture", team=team)
    execute(team, "F8", start)
    execute(team, "F8", start, "repeat")
    assert Notification.objects.filter(kind="N7", user__engineer__team=team).count() == 3
    assert len(Notification.objects.get(kind="N7", user=actors["engineer"]).body.splitlines()) == 7
    execute(team, "F8", start + timedelta(days=7), "next-week")
    assert Notification.objects.filter(kind="N7", user__engineer__team=team).count() == 6
    record(job_inventory, team, "F8", "requested week; once per linked engineer; different week", messages=6)


@pytest.mark.parametrize("snapshot_ready", (True, False))
def test_f6_snapshot_dependency_and_noon_missing_fallback(
    actors, calendar_case, snapshot_ready, job_inventory
):
    team, first, _ = calendar_case
    JobSetting.objects.create(job_code="F5", enabled=True, params={"time": "06:00"})
    JobSetting.objects.create(job_code="F6", enabled=True, params={"time": "08:00"})
    tick_at(instant(team, first, time(6)))
    first_run = JobRun.objects.get(team=team, job_code="F5")
    tick_at(instant(team, first, time(8)))
    assert not JobRun.objects.filter(team=team, job_code="F6").exists()
    if snapshot_ready:
        run_job(first_run.pk)
        tick_at(instant(team, first, time(8)))
        assert JobRun.objects.filter(team=team, job_code="F6").count() == 1
    else:
        with pytest.raises(RuntimeError, match="Simulated"):
            run_job(first_run.pk, simulate_failure=True)
        tick_at(instant(team, first, time(11, 55)))
        assert not JobRun.objects.filter(team=team, job_code="F6").exists()
    tick_at(instant(team, first, time(12)))
    assert JobRun.objects.filter(team=team, job_code="F6").count() == 1
    run_job(JobRun.objects.get(team=team, job_code="F6").pk)
    notice = Notification.objects.get(kind="N4", user=actors["manager"])
    section = notice.content["sections"][0]
    assert len(section["rows"]) == (3 if snapshot_ready else 0)
    if not snapshot_ready:
        assert section["empty"] == "No scorecards for last week yet"
    record(
        job_inventory,
        team,
        "F6",
        "wait for F5; failed F5; noon fallback",
        snapshot_ready=snapshot_ready,
        digest_rows=len(section["rows"]),
    )


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_f5_executed_job_matches_every_closed_golden_engineer_week(job_inventory):
    from teamscorecard.rules.calendar import first_working_day_of_week
    from tests.golden.dataset import TODAY, build, cases

    expected = json.loads(Path("tests/golden/2026-10-29.json").read_text(encoding="utf-8"))["cases"]
    people = build()
    groups = {}
    checked = 0
    for person, start, end in cases(people):
        if end == TODAY:
            continue
        groups.setdefault((person.team_id, start), []).append(person)
    for (_, start), engineers in groups.items():
        team = engineers[0].team
        next_week = start + timedelta(days=7)
        day = first_working_day_of_week(Repository.team_fact(team), next_week)
        assert day is not None
        execute(team, "F5", day, "golden")
        for person in engineers:
            row = WeeklyScorecard.objects.get(engineer=person, week_start=start)
            golden = expected[f"{person.full_name}|{start}"]
            assert row.kpi_detail == golden["detail"]
            assert row.overall_status == (golden["overall_status"] or "")
            for name, value in golden["totals"].items():
                actual = getattr(row, name)
                assert actual is None if value is None else actual == Decimal(str(value))
            checked += 1
        record(
            job_inventory,
            team,
            "F5",
            "executed job versus frozen closed-week goldens",
            week=str(start),
            engineer_weeks=len(engineers),
        )
    assert checked == 77


@pytest.mark.parametrize("decision", ("approve", "reject", "cancel", "training", "expired", "no-approver"))
def test_f7_full_lifecycle_and_working_day_controls(
    actors, calendar_case, signed_client, settings, decision, job_inventory
):
    team, first, _ = calendar_case
    settings.OPS_MAILBOX = "ops@example.com"
    JobSetting.objects.create(job_code="F7", enabled=True)
    if decision == "no-approver":
        team.manager = team.technical_advisor = None
        team.save()
    # The Monday-to-Sunday window includes exactly Tuesday-Saturday for Custom.
    start, end = date(2026, 10, 19), date(2026, 10, 25)
    if first > start:
        with time_machine.travel(instant(team, date(2026, 10, 18), time(12)), tick=False):
            row = request_leave(
                actors["engineer"],
                actors["employee"],
                "training" if decision == "training" else "annual",
                start,
                end,
            )
    else:
        row = request_leave(
            actors["engineer"],
            actors["employee"],
            "training" if decision == "training" else "annual",
            start,
            end,
        )
    assert row.working_days == 5
    assert leave_approval(str(row.pk))["queued"] == 1
    assert leave_approval(str(row.pk))["queued"] == 1
    if decision == "no-approver":
        assert row.approver_id is None
        assert Notification.objects.filter(kind="N5", user=actors["engineer"]).count() == 1
        assert len(mail.outbox) == 1 and mail.outbox[0].to == ["ops@example.com"]
        record(job_inventory, team, "F7", decision, working_days=5, ops_alerts=1)
        return
    assert Notification.objects.filter(kind="N5", user=actors["manager"]).count() == 1
    if decision == "expired":
        with time_machine.travel(row.approval_expires_at - timedelta(seconds=1), tick=False):
            purge()
        row.refresh_from_db()
        assert row.approval_state == "pending"
        with time_machine.travel(row.approval_expires_at + timedelta(seconds=1), tick=False):
            purge()
            row.refresh_from_db()
            assert row.approval_state == "expired" and row.status == "requested"
            response = signed_client(actors["manager"]).post(
                f"/console/leave/{row.pk}", {"version": row.version, "action": "approve"}, secure=True
            )
            assert response.status_code == 302
        row.refresh_from_db()
        assert row.status == "approved" and row.approval_state == "decided"
    else:
        action = "approve" if decision == "training" else decision
        user = actors["engineer"] if action == "cancel" else actors["manager"]
        row, _ = decide_leave(
            user, row.pk, action, row.version, "Fictional decision" if action == "reject" else ""
        )
        assert row.status == {"approve": "approved", "reject": "rejected", "cancel": "cancelled"}[action]
    schedules = ScheduleDay.objects.filter(leave_request=row)
    assert schedules.count() == (5 if decision in {"approve", "training", "expired"} else 0)
    if decision == "training":
        assert all(
            item.is_working and item.planned_hours == 8 and item.availability == "training"
            for item in schedules
        )
    if decision in {"approve", "expired"}:
        assert all(
            not item.is_working and item.planned_hours == 0 and item.source == "leave_approval"
            for item in schedules
        )
    record(
        job_inventory, team, "F7", decision, working_days=5, state=row.status, schedule_days=schedules.count()
    )


def test_f9_all_quarter_months_and_manager_window(calendar_case, job_inventory):
    team, _, _ = calendar_case
    JobSetting.objects.create(job_code="F9", enabled=True, params={"time": "10:00"})
    fact = Repository.team_fact(team)
    for month in range(1, 13):
        candidates = dates(date(2026, month, 1), date(2026, month, 16))
        first = next(day for day in candidates if day.day <= 7 and is_team_working_day(fact, day))
        manager = next(day for day in candidates if day.day >= 10 and is_team_working_day(fact, day))
        for day in candidates:
            tick_at(instant(team, day, time(9, 55)))
            assert not JobRun.objects.filter(team=team, job_code="F9", run_date=day).exists()
            tick_at(instant(team, day, time(10)))
            run = JobRun.objects.filter(team=team, job_code="F9", run_date=day).first()
            should_run = month in {1, 4, 7, 10} and day in {first, manager}
            assert bool(run) == should_run
            if run:
                assert run.slot == ("engineers" if day == first else "managers")
                with time_machine.travel(instant(team, day, time(10)), tick=False):
                    run_job(run.pk)
        record(
            job_inventory,
            team,
            "F9",
            "quarter-only; first workday; manager 10-16; time",
            month=month,
            engineer_date=str(first),
            manager_date=str(manager),
        )
    assert JobRun.objects.filter(team=team, job_code="F9").count() == 8
    assert Notification.objects.filter(kind="N6", user__engineer__team=team).count() == 16


@pytest.mark.parametrize("rule", ("low", "high", "backlog", "compliance", "none"))
def test_f10_each_multiweek_rule_and_no_matching_email(actors, calendar_case, rule, job_inventory):
    team, first, _ = calendar_case
    previous = week_start(Repository.team_fact(team), first) - timedelta(days=7)
    for offset in range(3):
        for person in (actors["employee"], actors["peer_profile"], actors["manager_profile"]):
            row = snapshot([person], previous - timedelta(days=7 * offset))[0]
            row.utilization_pct, row.compliance_pct, row.backlog_end = Decimal(80), Decimal(100), 0
            if person == actors["employee"]:
                if rule == "low":
                    row.utilization_pct = Decimal(50)
                elif rule == "high":
                    row.utilization_pct = Decimal(95)
                elif rule == "backlog":
                    row.backlog_end = 30
                elif rule == "compliance":
                    row.compliance_pct = Decimal(80)
            row.save()
    result = execute(team, "F10", first)
    assert result["scorecards_missing"] == 0
    assert Notification.objects.filter(kind="N8").count() == (0 if rule == "none" else 1)
    deliver_all()
    assert len(mail.outbox) == (0 if rule == "none" else 1)
    if rule != "none":
        notice = Notification.objects.get(kind="N8")
        assert notice.user_id == actors["manager"].pk
        expected = {
            "low": "below the team red line for 2 weeks",
            "high": "above 90% for 3 weeks",
            "backlog": "Open backlog above the team red line",
            "compliance": "Logging compliance below 85%",
        }[rule]
        assert expected in notice.body and actors["employee"].full_name in notice.body
        assert actors["peer_profile"].full_name not in notice.body and not mail.outbox[0].cc
    record(job_inventory, team, "F10", rule, history_weeks=3, emails=len(mail.outbox))


def test_two_tick_workers_and_two_f1_workers_use_one_slot_and_one_draft(actors, calendar_case, job_inventory):
    team, first, _ = calendar_case
    JobSetting.objects.create(job_code="F1", enabled=True, params={"time": "07:00"})
    barrier = Barrier(2)

    def tick_worker():
        close_old_connections()
        try:
            barrier.wait(timeout=20)
            tick_at(instant(team, first, time(7)))
        finally:
            connections["default"].close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: tick_worker(), range(2)))
    run = JobRun.objects.get(team=team, job_code="F1")
    barrier = Barrier(2)

    def run_worker():
        close_old_connections()
        try:
            barrier.wait(timeout=20)
            return run_job(run.pk)
        finally:
            connections["default"].close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: run_worker(), range(2)))
    run.refresh_from_db()
    assert run.status == "succeeded" and JobRun.objects.filter(team=team).count() == 1
    assert DailyLog.objects.filter(engineer__team=team, log_date=first).count() == 3
    record(
        job_inventory, team, "F1", "two actual PostgreSQL tick and execution connections", slots=1, drafts=3
    )


def test_two_independent_leave_reviewers_have_one_winner(actors, calendar_case, job_inventory):
    team, first, _ = calendar_case
    row = request_leave(actors["engineer"], actors["employee"], "annual", first, first)
    barrier = Barrier(2)

    def reviewer(user_id):
        close_old_connections()
        try:
            user = User.objects.get(pk=user_id)
            barrier.wait(timeout=20)
            try:
                decide_leave(user, row.pk, "approve", row.version)
            except ValidationError:
                return "stale"
            return "approved"
        finally:
            connections["default"].close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(reviewer, (actors["manager"].pk, actors["ops"].pk)))
    assert sorted(outcomes) == ["approved", "stale"]
    row.refresh_from_db()
    assert row.status == "approved" and row.version == 2
    assert ScheduleDay.objects.filter(leave_request=row).count() == 1
    record(
        job_inventory,
        team,
        "F7",
        "two actual PostgreSQL reviewer connections",
        outcomes=outcomes,
        schedule_days=1,
    )


def test_failure_email_links_to_an_existing_restricted_run_view(
    actors, calendar_case, signed_client, settings, job_inventory
):
    team, first, _ = calendar_case
    settings.OPS_MAILBOX = "ops@example.com"
    run = JobRun.objects.create(job_code="F2", team=team, run_date=first, slot="forced")
    with pytest.raises(RuntimeError, match="Simulated"):
        run_job(run.pk, simulate_failure=True)
    run.refresh_from_db()
    assert run.status == "failed" and run.error_id and run.finished_at
    path = f"/console/admin/jobs/runs/{run.pk}"
    assert path in mail.outbox[0].body and mail.outbox[0].to == ["ops@example.com"]
    response = signed_client(actors["ops"]).get(path, secure=True)
    assert response.status_code == 200 and str(run.error_id).encode() in response_body(response)
    assert signed_client(actors["engineer"]).get(path, secure=True).status_code == 403
    alias = signed_client(actors["ops"]).get(f"/console/admin/jobs/runs?run={run.pk}", secure=True)
    assert alias.status_code == 200 and str(run.error_id).encode() in response_body(alias)
    assert (
        signed_client(actors["ops"]).get("/console/admin/jobs/runs?run=invalid", secure=True).status_code
        == 400
    )
    record(
        job_inventory,
        team,
        "failure",
        "persisted exception; valid scoped run link; malformed ID",
        state=run.status,
        ops_emails=1,
    )
