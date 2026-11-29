import logging
import smtplib
import traceback
import uuid
from datetime import time
from decimal import Decimal
from functools import partial
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from procrastinate.contrib.django import app

from teamscorecard.core.defaults import setting
from teamscorecard.core.models import AppSetting
from teamscorecard.daylog.models import DailyLog
from teamscorecard.notify.services import notify
from teamscorecard.org.models import Engineer, SupportTeam
from teamscorecard.rules.calendar import (
    dates,
    day_offset,
    is_employed,
    is_full_holiday,
    week_end,
    week_offset,
    week_start,
)
from teamscorecard.rules.display import metric
from teamscorecard.rules.jobs import (
    alert_history_depth,
    escalation_needed,
    missing_due_days,
    schedule_slot,
    weekly_alert_reasons,
)
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.workforce import pending_validation
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from teamscorecard.scorecards.models import WeeklyScorecard
from teamscorecard.scorecards.services import snapshot

from .content import day_label, manager_digest
from .models import JobRun, JobSetting


@app.periodic(cron="*/5 * * * *")
@app.task
def tick(timestamp):
    tick_at(timezone.now())


def tick_at(now):
    AppSetting.objects.update_or_create(key="worker_heartbeat", defaults={"value": now.isoformat()})
    for team in SupportTeam.objects.filter(is_active=True):
        fact = Repository.team_fact(team)
        for job in JobSetting.objects.filter(enabled=True).exclude(job_code__in=["F7", "F8", "housekeeping"]):
            at = team.reminder_time if job.job_code == "F2" else time.fromisoformat(job.params["time"])
            slot = schedule_slot(job.job_code, fact, now, at)
            if slot is None:
                continue
            local = now.astimezone(ZoneInfo(team.time_zone))
            if (
                job.job_code in {"F6", "F10"}
                and local.hour < 12
                and not JobRun.objects.filter(
                    team=team,
                    job_code="F5",
                    run_date=local.date(),
                    status="succeeded",
                ).exists()
            ):
                continue
            with transaction.atomic():
                run, created = JobRun.objects.get_or_create(
                    job_code=job.job_code,
                    team=team,
                    run_date=local.date(),
                    slot=slot[0],
                    defaults={"status": slot[1]},
                )
                if created and slot[1] == "queued":
                    transaction.on_commit(partial(execute.defer, run_id=str(run.pk)))


@app.task
def execute(run_id):
    run_job(run_id)


def run_job(run_id, simulate_failure=False):
    with transaction.atomic():
        run = JobRun.objects.select_for_update().get(pk=run_id)
        if run.status not in {"queued", "failed"}:
            return run.summary
        run.status, run.started_at = "running", timezone.now()
        run.save()
    try:
        if simulate_failure:
            raise RuntimeError("Simulated staging failure")
        summary = perform(run)
    except Exception as error:
        # This is the job boundary: persist a failure and alert; never return a success fallback.
        run.status, run.error_id = "failed", uuid.uuid4()
        run.error_text = "Job failed. Consult restricted server diagnostics using this error ID."
        run.finished_at = timezone.now()
        run.save()
        logger = logging.getLogger("teamscorecard.jobs")
        logger.error(
            "job_failed",
            extra={
                "error_id": str(run.error_id),
                "job_code": run.job_code,
                "exception_type": type(error).__name__,
                "frames": [
                    f"{frame.name}:{frame.lineno}" for frame in traceback.extract_tb(error.__traceback__)
                ],
            },
        )
        if settings.OPS_MAILBOX:
            try:
                send_mail(
                    f"Team ScoreCard job failed: {run.job_code}",
                    f"Error ID {run.error_id}. {settings.APP_BASE_URL}/console/admin/jobs/runs/{run.pk}",
                    settings.DEFAULT_FROM_EMAIL,
                    [settings.OPS_MAILBOX],
                    fail_silently=False,
                )
            except (smtplib.SMTPException, OSError):
                logger.error("ops_alert_failed", extra={"error_id": str(run.error_id)})
        raise
    run.status, run.summary, run.finished_at = "succeeded", summary, timezone.now()
    run.save()
    return summary


def perform(run):
    team, today, code = run.team, run.run_date, run.job_code
    if code == "F7":
        return approval_notice(run.slot)
    if code == "housekeeping":
        from .retention import purge

        return purge()
    people = list(
        Engineer.objects.filter(team=team).select_related("team", "user", "job_role", "default_shift")
    )
    start = day_offset(today, -56)
    end = day_offset(today, 14)
    repo = Repository(people, start, end)
    counts = {"queued": 0, "skipped": 0, "already_queued": 0}

    def deliver(
        user, kind, title, body, link, engineer=None, channel="email", manager=False, cc=(), content=None
    ):
        outcome = notify(
            user,
            kind,
            title,
            body,
            link,
            engineer,
            channel,
            manager,
            cc,
            today,
            content={"team": team.name, **(content or {})},
        )
        key = (
            "skipped"
            if outcome["result"] == "skipped"
            else "already_queued"
            if outcome.get("reason")
            else "queued"
        )
        counts[key] += 1

    manager = team.manager or team.technical_advisor
    cc = (
        [team.technical_advisor.email]
        if team.manager and team.technical_advisor and team.manager_id != team.technical_advisor_id
        else []
    )
    active = [e for e in people if e.is_active and e.user_id and e.user.is_active]
    if code == "F5":
        fact = next(iter(repo.engineers.values()), None)
        if fact:
            previous = week_offset(week_start(fact.team, today), -1)
            eligible = [
                e
                for e in people
                if any(is_employed(repo.engineers[str(e.pk)], d) for d in dates(previous, week_end(previous)))
            ]
            rows = snapshot(eligible, previous)
            return {"snapshots": len(rows)}
    for e in active:
        facts = repo.day_facts(e.pk)
        current = next(d for d in facts if d.date == today)
        team_fact = repo.engineers[str(e.pk)].team
        missing = missing_due_days(facts, today, setting("BACKFILL_DAYS"))
        if code == "F1" and current.is_working:
            DailyLog.objects.get_or_create(
                engineer=e, log_date=today, defaults={"planned_hours": current.planned_hours}
            )
        elif code == "F2" and current.is_working and not current.is_final:
            open_days = [day_label(d.date) for d in missing if d.date >= week_start(team_fact, today)]
            deliver(
                e.user,
                "N1",
                "Time to log your day",
                f"Planned today: {metric(current.planned_hours, 'hours')}. "
                + (
                    "Still open this week: " + ", ".join(open_days) + "."
                    if open_days
                    else "Everything else this week is done."
                ),
                f"/my/log?date={today}",
                e,
                team.reminder_channel,
            )
        elif code == "F3" and missing:
            deliver(
                e.user,
                "N2",
                f"{len(missing)} days still to finish",
                "\n".join(f"{day_label(d.date)} - {d.log_status or 'not logged'}" for d in missing),
                "/my",
                e,
                team.reminder_channel,
            )
        elif code == "F4":
            score = repo.score(e.pk, week_start(team_fact, today), today)
            totals = score.totals
            still_open = [
                day_label(d.date)
                for d in facts
                if week_start(team_fact, today) <= d.date <= today and d.is_working and not d.is_final
            ]
            body = (
                f"Days submitted {totals['days_logged']} of {totals['days_scheduled']} scheduled. "
                f"Hours logged {metric(totals['logged_hours'], 'hours')}. "
                f"Cases resolved {metric(totals['cases_resolved'], 'cases_resolved')} "
                f"({metric(totals['fcr_cases'], 'fcr_cases')} on first contact). "
                "Still to finish: " + (", ".join(still_open) if still_open else "Nothing - well done.")
            )
            deliver(
                e.user,
                "N3",
                f"Your week so far - week of {day_label(week_start(team_fact, today))}",
                body,
                "/my",
                e,
                content={
                    "sections": [
                        {
                            "title": "Hours by category",
                            "headers": ["Category", "Hours"],
                            "rows": [
                                [name, metric(hours, "hours")]
                                for name, hours in score.hours_by_category.items()
                            ],
                            "empty": "No final time entries this week.",
                        }
                    ]
                },
            )
        elif code == "F8":
            schedule = {
                row.date: row
                for row in ScheduleDay.objects.filter(
                    engineer=e, date__range=(today, week_end(today))
                ).select_related("shift")
            }
            lines = []
            for day in facts:
                if not today <= day.date <= week_end(today):
                    continue
                row = schedule.get(day.date)
                availability = (
                    row.get_availability_display()
                    if row
                    else (
                        "Public holiday"
                        if is_full_holiday(team_fact, day.date)
                        else ("Remote" if e.work_mode == "remote" else "Office")
                        if day.is_working
                        else "Weekend / Off"
                    )
                )
                shift = row.shift if row and row.shift_id else e.default_shift
                start_at = (
                    row.start_at.astimezone(ZoneInfo(team.time_zone)).time()
                    if row and row.start_at
                    else shift.start
                    if shift
                    else None
                )
                end_at = (
                    row.end_at.astimezone(ZoneInfo(team.time_zone)).time()
                    if row and row.end_at
                    else shift.end
                    if shift
                    else None
                )
                times = f"{start_at:%H:%M}-{end_at:%H:%M}" if day.is_working and start_at and end_at else ""
                lines.append(
                    f"{day_label(day.date)} - {availability} | {times} | {metric(day.planned_hours, 'hours')}"
                )
            body = "\n".join(lines)
            deliver(
                e.user,
                "N7",
                f"Your schedule for the week of {day_label(today)}",
                body,
                "/my/leave",
                e,
                team.reminder_channel,
            )
        elif code == "F9" and run.slot != "managers":
            deliver(
                e.user,
                "N6",
                "Time for your quarterly skills check",
                "Rate yourself 0-4 and flag what you want to grow.",
                "/my/skills",
                e,
                team.reminder_channel,
            )
    if code == "F3" and manager:
        escalated = []
        for e in active:
            missing = missing_due_days(repo.day_facts(e.pk), today, 7)
            if escalation_needed(missing, team.escalation_days):
                escalated.append(
                    [e.full_name, str(len(missing)), ", ".join(day_label(d.date) for d in missing)]
                )
        if escalated:
            deliver(
                manager,
                "N2",
                f"Days not submitted - {team.name}",
                "The following days need a supportive follow-up.",
                f"/review?team={team.pk}",
                manager=True,
                cc=cc,
                content={
                    "sections": [
                        {
                            "title": "Days not submitted in the last 7 days",
                            "headers": ["Engineer", "Days not submitted", "Dates"],
                            "rows": escalated,
                        }
                    ]
                },
            )
    if code == "F6" and manager:
        previous = week_offset(week_start(Repository.team_fact(team), today), -1)
        latest = WeeklyScorecard.objects.filter(engineer__team=team, week_start=previous).select_related(
            "engineer"
        )
        deliver(
            manager,
            "N4",
            f"Weekly digest - {team.name} - week of {day_label(previous)}",
            "Last week's scorecards, the next 14 days and skill coverage.",
            "/console",
            manager=True,
            cc=cc,
            content=manager_digest(team, today, previous, latest, repo),
        )
    if code == "F9" and run.slot == "managers" and manager:
        pending = [
            row for row in Repository.ratings(people) if pending_validation(Repository.skill_facts([row])[0])
        ]
        deliver(
            manager,
            "N6",
            f"Skill ratings waiting for validation - {team.name}",
            "Review pending validations in the Skill Matrix.",
            f"/skills/matrix?team={team.pk}&mode=pending",
            manager=True,
            content={
                "sections": [
                    {
                        "title": "Pending validations",
                        "headers": ["Engineer", "Skill", "Self level", "Last assessed"],
                        "rows": [
                            [
                                row.engineer.full_name,
                                row.skill.name,
                                str(row.self_level),
                                day_label(row.assessed_on) if row.assessed_on else "Not assessed",
                            ]
                            for row in pending
                        ],
                        "empty": "No ratings waiting for validation.",
                    }
                ]
            },
        )
    if code == "F10" and manager:
        alerts = []
        missing_scorecards = 0
        previous = week_offset(week_start(Repository.team_fact(team), today), -1)
        low_weeks, high_weeks = setting("ALERT_LOW_UTIL_WEEKS"), setting("ALERT_HIGH_UTIL_WEEKS")
        for e in people:
            rows = list(
                WeeklyScorecard.objects.filter(engineer=e, week_start__lte=previous).order_by("-week_start")[
                    : alert_history_depth(low_weeks, high_weeks)
                ]
            )
            history = Repository.alert_facts(rows)
            if not history or history[0].week_start != previous:
                missing_scorecards += 1
            reasons = weekly_alert_reasons(
                repo.engineers[str(e.pk)],
                history,
                repo.targets,
                previous,
                low_weeks,
                high_weeks,
                Decimal(setting("ALERT_HIGH_UTIL_PCT")),
                Decimal(setting("ALERT_COMPLIANCE_PCT")),
            )
            if reasons:
                alerts.append(f"{e.full_name}: {' '.join(reasons)}")
        if alerts:
            deliver(
                manager,
                "N8",
                f"Private - check-in suggestions - {team.name}",
                "\n".join(alerts)
                + "\nAsk how the week felt, check for hidden work and agree one small next step. This note is private to you.",
                "/console",
                manager=True,
            )
        return {
            **counts,
            "engineers": len(active),
            "scorecards_missing": missing_scorecards,
            "note": "No scorecards for last week yet" if missing_scorecards else "",
        }
    return {**counts, "engineers": len(active)}


@app.task
def leave_approval(leave_id):
    row = LeaveRequest.objects.select_related("engineer__team").get(pk=leave_id)
    enabled = JobSetting.objects.filter(job_code="F7", enabled=True).exists()
    run, _ = JobRun.objects.get_or_create(
        job_code="F7",
        team=row.engineer.team,
        run_date=row.created_at.date(),
        slot=str(row.pk),
        defaults={
            "status": "queued" if enabled else "skipped",
            "summary": {} if enabled else {"reason": "F7 is disabled"},
        },
    )
    return run_job(run.pk)


def approval_notice(leave_id):
    row = LeaveRequest.objects.select_related("engineer__team", "approver", "engineer__user").get(pk=leave_id)
    if row.status != "requested":
        return {"skipped": 1, "reason": "Request already decided"}
    if row.approver:
        impacts = Repository.leave_impact(row)
        notify(
            row.approver,
            "N5",
            f"Leave request: {row.engineer.full_name} - {row.get_leave_type_display()}",
            f"{day_label(row.start_date)} - {day_label(row.end_date)}, {row.working_days} working days. "
            f"This request waits {setting('APPROVAL_EXPIRY_DAYS')} days, then stays open in the console.",
            f"/console/leave/{row.pk}",
            row.engineer,
            "push_email",
            manager=True,
            content={
                "team": row.engineer.team.name,
                "sections": [
                    {
                        "title": "Staffing impact",
                        "headers": ["Day", "Before", "After", "Minimum", "Planning", "Also away"],
                        "rows": [
                            [
                                day_label(item["date"]),
                                str(item["before"]),
                                str(item["after"]),
                                str(item["minimum"]),
                                ("Below minimum. " if item["below_minimum"] else "")
                                + ("Estimate" if item["estimate"] else "Scheduled"),
                                ", ".join(item["away"]) or "None",
                            ]
                            for item in impacts
                        ],
                        "empty": "No remaining working days.",
                    }
                ],
            },
        )
    else:
        notify(
            row.engineer.user,
            "N5",
            "Leave request needs an approver",
            "Ask Ops to configure a team reviewer.",
            "/my/leave",
            row.engineer,
        )
        if settings.OPS_MAILBOX:
            send_mail(
                "Team ScoreCard leave request needs an approver",
                f"Configure team reviewers. Request {row.pk}",
                settings.DEFAULT_FROM_EMAIL,
                [settings.OPS_MAILBOX],
            )
    return {"queued": 1}


@app.periodic(cron="0 2 * * *")
@app.task
def housekeeping(timestamp):
    if not JobSetting.objects.filter(job_code="housekeeping", enabled=True).exists():
        return {"skipped": 1, "reason": "Housekeeping is disabled"}
    run, _ = JobRun.objects.get_or_create(
        job_code="housekeeping", team=None, run_date=timezone.now().date(), slot="daily"
    )
    return run_job(run.pk)
