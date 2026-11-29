from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .calendar import (
    analytics_week,
    dates,
    is_full_holiday,
    is_working_day,
    month_shift,
    planned_hours,
    schedule_label,
    team_today,
    week_start,
)
from .facts import DayFact, EngineerFact, ScheduleFact, TeamFact

LOG_VIEWS = (
    ("submitted", "Submitted - awaiting review"),
    ("exceptions", "Exceptions"),
    ("returned", "Returned for correction"),
    ("drafts", "Drafts - last 7 days"),
    ("week", "My teams - this week"),
    ("today", "Today's logs"),
    ("month", "Daily logs - last 30 days"),
    ("approved", "Approved"),
    ("all", "All logs"),
)
PLANNER_VIEWS = (
    ("week", "This week"),
    ("next", "Next week"),
    ("today", "Today's availability"),
    ("fortnight", "Next 14 days"),
    ("away", "Next 14 days - leave and holidays"),
)


def record_windows(now: datetime, team: TeamFact | None = None) -> dict:
    if now.tzinfo is None:
        raise ValueError("An aware instant is required for record-list dates.")
    today = team_today(team, now) if team else now.date()
    week = week_start(team, today) if team else analytics_week(today)
    return {
        "today": today,
        "year_start": date(today.year, 1, 1),
        "year_end": date(today.year, 12, 31),
        "last_seven": today - timedelta(days=6),
        "follow_up_end": today + timedelta(days=13),
        "last_week": week - timedelta(days=7),
        "last_eight": week - timedelta(days=56),
        "six_months": month_shift(today.replace(day=1), -5),
    }


def planner_window(team: TeamFact | None, anchor: date, view: str, today: date) -> dict:
    if view not in dict(PLANNER_VIEWS) or abs((anchor - today).days) > 365:
        raise ValueError("Choose a schedule view and date within one year.")
    start = week_start(team, anchor) if team else analytics_week(anchor)
    if view == "next":
        start += timedelta(days=7)
    elif view in {"today", "fortnight", "away"}:
        start = anchor
    length = 1 if view == "today" else 14 if view in {"fortnight", "away"} else 7
    return {
        "start": start,
        "days": dates(start, start + timedelta(days=length - 1)),
        "previous": anchor - timedelta(days=length),
        "next": anchor + timedelta(days=length),
    }


def default_schedule(engineer: EngineerFact, day: date, work_mode: str) -> dict:
    holiday = is_full_holiday(engineer.team, day)
    working = is_working_day(engineer, day)
    return {
        "availability": "public_holiday"
        if holiday
        else "remote"
        if working and work_mode == "remote"
        else "office"
        if working
        else "off",
        "planned_hours": planned_hours(engineer, day),
        "source": "holiday_calendar" if holiday else "manual",
    }


def planner_grid(
    engineers: tuple[EngineerFact, ...],
    days: tuple[date, ...],
    schedules: dict[tuple[str, date], ScheduleFact],
    *,
    away_only: bool = False,
) -> dict:
    rows = []
    counts: Counter[str] = Counter()
    absences = {"Away", "annual_leave", "sick_leave", "comp_off", "training", "public_holiday"}
    for engineer in engineers:
        cells = []
        for day in days:
            row = schedules.get((engineer.id, day))
            label = schedule_label(engineer, day, row)
            visible = not away_only or label in absences
            if visible:
                counts[label] += 1
            cells.append(
                {"date": day, "label": label, "visible": visible, "hours": planned_hours(engineer, day, row)}
            )
        if not away_only or any(cell["visible"] for cell in cells):
            rows.append({"engineer_id": engineer.id, "cells": cells})
    return {
        "rows": rows,
        "availability": tuple({"name": name, "value": count} for name, count in sorted(counts.items())),
    }


@dataclass(frozen=True)
class LogWindow:
    start: date | None = None
    end: date | None = None
    status: str | None = None
    exceptions: bool = False


def log_window(view: str, team: TeamFact, today: date) -> LogWindow:
    if view == "drafts":
        return LogWindow(today - timedelta(days=6), today, "draft")
    if view == "week":
        return LogWindow(week_start(team, today), today)
    if view == "today":
        return LogWindow(today, today)
    if view == "month":
        return LogWindow(today - timedelta(days=29), today)
    if view in {"submitted", "returned", "approved"}:
        return LogWindow(status=view)
    if view == "exceptions":
        return LogWindow(exceptions=True)
    if view == "all":
        return LogWindow()
    raise ValueError("Choose a daily-log view.")


def home_window(today: date, backfill: int) -> tuple[date, date]:
    if backfill < 0:
        raise ValueError("The editing window must not be negative.")
    return today - timedelta(days=max(6, backfill)), today


def home_day(day: DayFact, availability: str) -> dict[str, str]:
    status = day.log_status or (
        "public_holiday"
        if availability == "public_holiday"
        else "off"
        if not day.is_working
        else "not_logged"
    )
    labels = {
        "not_logged": "Not logged",
        "draft": "Draft saved",
        "submitted": "Submitted",
        "returned": "Returned",
        "approved": "Approved",
        "off": "Off",
        "public_holiday": "Public holiday",
    }
    return {
        "status": status,
        "label": labels[status],
        "short_action": "Fix" if status == "returned" else "Finish" if status == "draft" else "Log now",
        "action": "Fix and resubmit"
        if status == "returned"
        else "Continue"
        if status == "draft"
        else "Log my day"
        if status == "not_logged"
        else "View",
    }


def home_rows(
    engineer: EngineerFact,
    facts: tuple[DayFact, ...],
    schedules: dict[tuple[str, date], ScheduleFact],
    today: date,
    backfill: int,
) -> dict:
    earliest = today - timedelta(days=backfill)

    def card(day):
        return {
            "day": day,
            **home_day(day, schedule_label(engineer, day.date, schedules.get((engineer.id, day.date)))),
        }

    return {
        "week": tuple(card(day) for day in facts if today - timedelta(days=6) <= day.date <= today),
        "earlier": tuple(
            card(day) for day in facts if earliest <= day.date < today and day.is_due and not day.is_final
        ),
    }


def dashboard_periods(teams: tuple[TeamFact, ...], now: datetime) -> dict:
    return {
        team.id: {"today": today, "start": week_start(team, today)}
        for team in teams
        for today in (team_today(team, now),)
    }


def health_period(now: datetime) -> dict:
    return {"since": now - timedelta(hours=24), "today": now.date()}


def today_roster(
    engineers: tuple[EngineerFact, ...],
    facts: dict[str, tuple[DayFact, ...]],
    schedules: dict[tuple[str, date], ScheduleFact],
    periods: dict,
) -> dict:
    availability: Counter[str] = Counter()
    missing = []
    for engineer in engineers:
        today = periods[engineer.team.id]["today"]
        day = next(row for row in facts[engineer.id] if row.date == today)
        availability[schedule_label(engineer, today, schedules.get((engineer.id, today)))] += 1
        if day.is_working and not day.is_final:
            missing.append(
                {
                    "engineer_id": engineer.id,
                    "name": engineer.name,
                    "date": today,
                    "status": day.log_status or "not_logged",
                    "team_id": engineer.team.id,
                }
            )
    return {
        "availability": tuple({"name": name, "value": count} for name, count in sorted(availability.items())),
        "missing": tuple(missing),
    }
