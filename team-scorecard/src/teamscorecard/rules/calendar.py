import calendar
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from zoneinfo import ZoneInfo

from .facts import ZERO, EngineerFact, ScheduleFact, TeamFact

WORKING_AVAILABILITY = ("office", "remote", "on_call", "training")
SUN_THU = frozenset(range(5))
MON_FRI = frozenset(range(1, 6))
DEFAULT_WORK_HOURS = Decimal(8)


def day_offset(day: date, days: int) -> date:
    return day + timedelta(days=days)


def week_offset(day: date, weeks: int) -> date:
    return day_offset(day, 7 * weeks)


def week_end(start: date) -> date:
    return day_offset(start, 6)


def instant_offset(now: datetime, days: int = 0, *, hours: int = 0, minutes: int = 0) -> datetime:
    if now.tzinfo is None:
        raise ValueError("An aware instant is required.")
    return now + timedelta(days=days, hours=hours, minutes=minutes)


def within_schedule_horizon(day: date, today: date, days: int = 365) -> bool:
    return abs((day - today).days) <= days


def analytics_range_allowed(start: date, today: date) -> bool:
    return day_offset(today, -366 * 3) <= start <= today


def schedule_state(availability: str, hours: Decimal) -> tuple[bool, Decimal]:
    working = availability in WORKING_AVAILABILITY
    return working, hours if working else Decimal(0)


def dates(start: date, end: date) -> tuple[date, ...]:
    return tuple(start + timedelta(days=n) for n in range((end - start).days + 1))


def upcoming_days(today: date) -> tuple[date, ...]:
    return dates(today, today + timedelta(days=13))


def sunday_weekday(day: date) -> int:
    return (day.weekday() + 1) % 7


def team_days(team: TeamFact) -> frozenset[int]:
    if team.work_week == "mon_fri":
        return MON_FRI
    if team.work_week == "custom" and team.working_days:
        return frozenset(team.working_days)
    return SUN_THU


def week_start(team: TeamFact, day: date) -> date:
    start = 1 if team.work_week == "mon_fri" else 0
    return day - timedelta(days=(sunday_weekday(day) - start) % 7)


def team_today(team: TeamFact, now: datetime) -> date:
    if now.tzinfo is None:
        raise ValueError("An aware UTC instant is required.")
    return now.astimezone(ZoneInfo(team.time_zone)).date()


def is_full_holiday(team: TeamFact, day: date) -> bool:
    return any(
        h.date == day and not h.half_day and h.office.strip().casefold() == team.office.strip().casefold()
        for h in team.holidays
    )


def is_team_working_day(team: TeamFact, day: date) -> bool:
    return sunday_weekday(day) in team_days(team) and not is_full_holiday(team, day)


def first_working_day_of_week(team: TeamFact, day: date) -> date | None:
    start = week_start(team, day)
    return next((d for d in dates(start, start + timedelta(days=6)) if is_team_working_day(team, d)), None)


def last_working_day_of_week(team: TeamFact, day: date) -> date | None:
    start = week_start(team, day)
    return next(
        (d for d in reversed(dates(start, start + timedelta(days=6))) if is_team_working_day(team, d)), None
    )


@lru_cache(maxsize=1024)
def team_working_days_in_month(team: TeamFact, year: int, month: int) -> int:
    return sum(
        is_team_working_day(team, date(year, month, day))
        for day in range(1, calendar.monthrange(year, month)[1] + 1)
    )


def is_employed(e: EngineerFact, day: date) -> bool:
    return (e.start_date is None or day >= e.start_date) and (e.left_on is None or day <= e.left_on)


def is_working_day(e: EngineerFact, day: date, row: ScheduleFact | None = None) -> bool:
    return is_employed(e, day) and (row.is_working if row else is_team_working_day(e.team, day))


def day_plan(
    e: EngineerFact, day: date, row: ScheduleFact | None = None, log_planned: Decimal | None = None
) -> tuple[bool, Decimal]:
    if not is_working_day(e, day, row):
        return False, ZERO
    if row is not None and row.planned_hours is not None:
        return True, row.planned_hours
    if log_planned is not None:
        return True, log_planned
    if e.capacity_hours is not None:
        return True, e.capacity_hours
    if e.team.standard_hours is not None:
        return True, e.team.standard_hours
    return True, DEFAULT_WORK_HOURS


def planned_hours(
    e: EngineerFact, day: date, row: ScheduleFact | None = None, log_planned: Decimal | None = None
) -> Decimal:
    return day_plan(e, day, row, log_planned)[1]


def period(team: TeamFact, today: date, mode: str = "week", anchor: date | None = None) -> tuple[date, date]:
    if anchor and anchor > today:
        raise ValueError("Future periods are not available.")
    if mode == "month":
        start = (anchor or today).replace(day=1)
        end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
        return start, min(end, today)
    if mode != "week":
        raise ValueError("Choose week or month.")
    start = week_start(team, anchor) if anchor else week_start(team, today) - timedelta(days=7)
    return start, min(start + timedelta(days=6), today)


def analytics_week(day: date) -> date:
    return day - timedelta(days=sunday_weekday(day))


def analytics_period(today: date, anchor: date | None = None, weeks: int = 1) -> tuple[date, date]:
    if not 1 <= weeks <= 8:
        raise ValueError("Choose between one and eight analytics weeks.")
    if anchor and anchor > today:
        raise ValueError("Future periods are not available.")
    latest = analytics_week(anchor) if anchor else analytics_week(today) - timedelta(days=7)
    return latest - timedelta(days=7 * (weeks - 1)), min(latest + timedelta(days=6), today)


def analytics_windows(today: date, anchor: date | None = None, weeks: int = 1) -> dict:
    start, end = analytics_period(today, anchor, weeks)
    previous_end = start - timedelta(days=1)
    previous_start = start - timedelta(days=7 * weeks)
    firsts = tuple(analytics_week(today) - timedelta(days=7 * offset) for offset in range(8, 0, -1))
    trends = tuple((first, first + timedelta(days=6)) for first in firsts)
    return {
        "start": start,
        "end": end,
        "previous_start": previous_start,
        "previous_end": previous_end,
        "trend_weeks": trends,
        "selected_weeks": tuple(
            (start + timedelta(days=7 * offset), min(start + timedelta(days=7 * offset + 6), end))
            for offset in range(weeks)
        ),
        "load_start": min(previous_start, trends[0][0]),
        "load_end": max(today, end),
        "score_load_end": max(end, trends[-1][1]),
        "anchor": analytics_week(end),
    }


@lru_cache(maxsize=1024)
def month_shift(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def scorecard_navigation(
    team: TeamFact, today: date, start: date, end: date, mode: str, *, analytics: bool = False
) -> dict[str, date | None]:
    if mode == "month":
        following = month_shift(start, 1)
        return {
            "previous": month_shift(start, -1),
            "next": following if following <= today else None,
            "latest": today.replace(day=1),
        }
    if mode != "week":
        raise ValueError("Choose week or month.")
    anchor = analytics_week(end) if analytics else start
    latest = analytics_week(today) if analytics else week_start(team, today)
    following = anchor + timedelta(days=7)
    return {
        "previous": anchor - timedelta(days=7),
        "next": following if following <= today else None,
        "latest": latest - timedelta(days=7),
    }


def log_navigation(day: date, today: date, window: int) -> dict[str, date | None]:
    if window < 0:
        raise ValueError("The editing window must not be negative.")
    earliest = today - timedelta(days=window)
    inside = earliest <= day <= today
    return {
        "previous": day - timedelta(days=1) if inside and day > earliest else None,
        "next": day + timedelta(days=1) if inside and day < today else None,
        "today": today,
    }


def schedule_window(team: TeamFact | None, anchor: date) -> dict:
    start = week_start(team, anchor) if team else analytics_week(anchor)
    return {
        "start": start,
        "days": dates(start, start + timedelta(days=13)),
        "previous": start - timedelta(days=14),
        "next": start + timedelta(days=14),
    }


def analytics_schedule_window(
    today: date,
    team: TeamFact | None = None,
    start: date | None = None,
    end: date | None = None,
    anchor: date | None = None,
) -> dict:
    current = schedule_window(team, today)
    selected = schedule_window(team, anchor or today)
    first, last = start or selected["start"], end or selected["days"][-1]
    if first > last or first < current["start"] - timedelta(days=42) or last > current["days"][-1]:
        raise ValueError("Choose ordered schedule dates from the six preceding weeks through next week.")
    return {"start": first, "end": last, "days": dates(first, last)}


def availability_kind(value: str) -> str:
    return "away" if value in {"Away", "annual_leave", "sick_leave", "comp_off"} else value


def schedule_label(e: EngineerFact, day: date, row: ScheduleFact | None = None) -> str:
    if row:
        return row.availability
    if is_full_holiday(e.team, day):
        return "public_holiday"
    return "not_scheduled" if is_working_day(e, day) else "off"
