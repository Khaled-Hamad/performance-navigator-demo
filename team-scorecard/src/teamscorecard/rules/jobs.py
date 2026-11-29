from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from .calendar import (
    dates,
    day_offset,
    first_working_day_of_week,
    is_team_working_day,
    last_working_day_of_week,
    week_end,
)
from .engine import resolve_target
from .facts import AlertSnapshotFact, DayFact, EngineerFact, TargetFact, TeamFact


def missing_due_days(facts: tuple[DayFact, ...], today: date, days: int) -> tuple[DayFact, ...]:
    cutoff = day_offset(today, -days)
    return tuple(day for day in facts if cutoff <= day.date < today and day.is_due and not day.is_final)


def escalation_needed(missing: tuple[DayFact, ...], threshold: int) -> bool:
    return bool(missing) and len(missing) >= threshold


def backup_overdue(last: datetime | None, now: datetime) -> bool:
    return last is None or last < now - timedelta(hours=26)


def alert_history_depth(low_weeks: int, high_weeks: int) -> int:
    return max(low_weeks, high_weeks)


def weekly_alert_reasons(
    engineer: EngineerFact,
    snapshots: tuple[AlertSnapshotFact, ...],
    targets: tuple[TargetFact, ...],
    previous: date,
    low_weeks: int,
    high_weeks: int,
    high_pct: Decimal,
    compliance_pct: Decimal,
) -> tuple[str, ...]:
    if not snapshots or snapshots[0].week_start != previous:
        return ()
    team_targets = tuple(target for target in targets if target.scope == "team")
    utilization = resolve_target(engineer, "utilization", team_targets, previous, week_end(previous))
    backlog = resolve_target(engineer, "open_backlog", team_targets, previous, week_end(previous))
    history = tuple(
        {
            "week_start": row.week_start.isoformat(),
            "utilization": row.utilization,
            "backlog": row.backlog,
            "compliance": row.compliance,
        }
        for row in snapshots
    )
    return alert_reasons(
        history,
        utilization.red if utilization is not None else Decimal(60),
        backlog.red if backlog is not None else Decimal(20),
        low_weeks,
        high_weeks,
        high_pct,
        compliance_pct,
    )


def schedule_slot(code: str, team: TeamFact, now: datetime, at: time) -> tuple[str, str] | None:
    local = now.astimezone(ZoneInfo(team.time_zone))
    today = local.date()
    if not is_team_working_day(team, today):
        return None
    slot = "daily"
    if code in {"F5", "F6", "F10"} and first_working_day_of_week(team, today) != today:
        return None
    if code == "F4" and last_working_day_of_week(team, today) != today:
        return None
    if code == "F9":
        if today.month not in {1, 4, 7, 10}:
            return None
        first = next(
            (d for d in dates(today.replace(day=1), today.replace(day=7)) if is_team_working_day(team, d)),
            None,
        )
        manager = next(
            (d for d in dates(today.replace(day=10), today.replace(day=16)) if is_team_working_day(team, d)),
            None,
        )
        if today == first:
            slot = "engineers"
        elif today == manager:
            slot = "managers"
        else:
            return None
    if local.time().replace(tzinfo=None) < at:
        return None
    # Compare local wall time, not UTC elapsed time, so folds never create another slot.
    deadline = datetime.combine(today, at)
    grace = {"F1": 5, "F2": 2, "F3": 3, "F4": 4}.get(code)
    if grace is not None:
        deadline = datetime.combine(today, time(12)) if code == "F1" else deadline + timedelta(hours=grace)
        if local.replace(tzinfo=None) > deadline:
            return slot, "skipped"
    return slot, "queued"


def alert_reasons(
    history: tuple[dict, ...],
    low_red: Decimal,
    backlog_red: Decimal,
    low_weeks: int = 2,
    high_weeks: int = 3,
    high_pct: Decimal = Decimal(90),
    compliance_pct: Decimal = Decimal(85),
) -> tuple[str, ...]:
    reasons = []

    def streak(n, predicate):
        rows = history[:n]
        from datetime import date

        consecutive = all(
            (date.fromisoformat(rows[i]["week_start"]) - date.fromisoformat(rows[i + 1]["week_start"])).days
            == 7
            for i in range(len(rows) - 1)
        )
        return len(rows) == n and consecutive and all(predicate(r) for r in rows)

    if streak(low_weeks, lambda r: r["utilization"] is not None and Decimal(r["utilization"]) < low_red):
        reasons.append(f"Utilization below the team red line for {low_weeks} weeks.")
    if streak(high_weeks, lambda r: r["utilization"] is not None and Decimal(r["utilization"]) > high_pct):
        reasons.append(f"Utilization above {high_pct}% for {high_weeks} weeks.")
    if history:
        latest = history[0]
        if latest["backlog"] is not None and Decimal(latest["backlog"]) > backlog_red:
            reasons.append("Open backlog above the team red line.")
        if latest["compliance"] is not None and Decimal(latest["compliance"]) < compliance_pct:
            reasons.append(f"Logging compliance below {compliance_pct}%.")
    return tuple(reasons)
