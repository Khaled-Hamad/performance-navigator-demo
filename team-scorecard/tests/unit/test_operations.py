from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest

from teamscorecard.rules.facts import (
    DayFact,
    EngineerFact,
    EntryInput,
    HolidayFact,
    LogRecordFact,
    ReviewFact,
    ScheduleFact,
    TeamFact,
)
from teamscorecard.rules.operations import (
    dashboard_periods,
    default_schedule,
    health_period,
    home_day,
    home_rows,
    home_window,
    log_window,
    planner_grid,
    planner_window,
    record_windows,
    today_roster,
)
from teamscorecard.rules.validation import review_flags


def test_record_list_windows_use_aware_instants_and_native_team_dates():
    now = datetime(2026, 10, 29, 23, 30, tzinfo=UTC)
    window = record_windows(now)
    assert window["today"] == date(2026, 10, 29) and window["last_seven"] == date(2026, 10, 23)
    assert window["year_start"] == date(2026, 1, 1) and window["year_end"] == date(2026, 12, 31)
    assert window["six_months"] == date(2026, 5, 1) and window["follow_up_end"] == date(2026, 11, 11)
    assert window["last_week"] == date(2026, 10, 18) and window["last_eight"] == date(2026, 8, 30)
    assert record_windows(now, TeamFact("t", "Cairo", "Africa/Cairo"))["today"] == date(2026, 10, 30)
    with pytest.raises(ValueError):
        record_windows(now.replace(tzinfo=None))


def test_planner_windows_defaults_and_absence_filter_are_shared_pure_rules():
    today = date(2026, 10, 29)
    team = TeamFact("m", "Dublin", "Europe/Dublin", "mon_fri")
    assert planner_window(team, today, "week", today)["start"] == date(2026, 10, 26)
    assert planner_window(None, today, "week", today)["start"] == date(2026, 10, 25)
    assert planner_window(team, today, "next", today)["start"] == date(2026, 11, 2)
    assert planner_window(team, today, "today", today)["days"] == (today,)
    for view in ("fortnight", "away"):
        window = planner_window(team, today, view, today)
        assert len(window["days"]) == 14 and window["days"][0] == today
        assert window["previous"] == date(2026, 10, 15) and window["next"] == date(2026, 11, 12)
    for view, anchor in (("bad", today), ("week", today - timedelta(days=366))):
        with pytest.raises(ValueError):
            planner_window(team, anchor, view, today)
    person = EngineerFact("e", team, capacity_hours=Decimal(6))
    assert default_schedule(person, today, "office")["availability"] == "office"
    assert default_schedule(person, today, "remote")["planned_hours"] == 6
    assert default_schedule(person, today, "remote")["availability"] == "remote"
    assert default_schedule(person, date(2026, 10, 31), "remote")["availability"] == "off"
    holiday = replace(person, team=replace(team, holidays=(HolidayFact(today, "Dublin"),)))
    assert default_schedule(holiday, today, "remote") == {
        "availability": "public_holiday",
        "planned_hours": Decimal(0),
        "source": "holiday_calendar",
    }
    people = (person, replace(person, id="other"))
    days = (today, today + timedelta(days=1))
    schedules = {("e", today): ScheduleFact(today, False, Decimal(0), "Away")}
    grid = planner_grid(people, days, schedules)
    assert len(grid["rows"]) == 2 and sum(row["value"] for row in grid["availability"]) == 4
    away = planner_grid(people, days, schedules, away_only=True)
    assert len(away["rows"]) == 1
    assert away["rows"][0]["cells"][0]["visible"] and not away["rows"][0]["cells"][1]["visible"]
    assert away["availability"] == ({"name": "Away", "value": 1},)
    assert planner_grid((), (), {}, away_only=True) == {"rows": [], "availability": ()}


@pytest.mark.parametrize(
    ("status", "label"),
    (
        ("draft", "Draft"),
        ("submitted", "Submitted"),
        ("returned", "Returned for correction"),
        ("approved", "Approved"),
    ),
)
def test_log_projection_uses_human_status_labels(status, label):
    log = LogRecordFact(
        pk=UUID(int=1),
        engineer_id=UUID(int=2),
        log_date=date(2026, 10, 29),
        status=status,
        planned_hours=Decimal(8),
        new_cases=0,
        cases_resolved=1,
        fcr_cases=1,
        backlog=0,
        escalations=0,
        total_hours=Decimal(8),
        productive_hours=Decimal(8),
        highlights="",
        blockers="",
        review_comment="",
    )
    assert log.get_status_display() == label


def test_home_status_actions_and_backfill_have_real_calendar_boundaries():
    today = date(2026, 10, 29)
    day = DayFact("e", today, True, Decimal(8), None, False, False)
    assert home_day(day, "not_scheduled")["action"] == "Log my day"
    assert home_day(replace(day, is_working=False), "public_holiday")["label"] == "Public holiday"
    assert home_day(replace(day, is_working=False), "off")["label"] == "Off"
    for status, action in (
        ("draft", "Continue"),
        ("returned", "Fix and resubmit"),
        ("approved", "View"),
        ("submitted", "View"),
    ):
        assert home_day(replace(day, log_status=status), "not_scheduled")["action"] == action
    assert home_window(today, 1) == (today - timedelta(days=6), today)
    assert home_window(today, 10) == (today - timedelta(days=10), today)
    with pytest.raises(ValueError):
        home_window(today, -1)
    facts = tuple(replace(day, date=today - timedelta(days=offset), is_due=True) for offset in range(8))
    person = EngineerFact("e", TeamFact("t", "Cairo", "Africa/Cairo"))
    rows = home_rows(person, facts, {}, today, 1)
    assert len(rows["week"]) == 7 and len(rows["earlier"]) == 1
    assert rows["earlier"][0]["short_action"] == "Log now"


def test_team_today_uses_each_timezone_and_keeps_away_masked():
    now = datetime(2026, 10, 29, 23, 30, tzinfo=UTC)
    cairo = TeamFact("c", "Cairo", "Africa/Cairo")
    dublin = TeamFact("d", "Dublin", "Europe/Dublin", "mon_fri")
    periods = dashboard_periods((cairo, dublin), now)
    assert periods["c"]["today"] == date(2026, 10, 30)
    assert periods["d"]["today"] == date(2026, 10, 29)
    assert periods["c"]["start"] == date(2026, 10, 25)
    assert periods["d"]["start"] == date(2026, 10, 26)
    people = (EngineerFact("c", cairo), EngineerFact("d", dublin), EngineerFact("away", dublin))
    facts = {
        person.id: (
            DayFact(
                person.id, periods[person.team.id]["today"], person.id == "d", Decimal(8), None, False, False
            ),
        )
        for person in people
    }
    rows = {("away", date(2026, 10, 29)): ScheduleFact(date(2026, 10, 29), False, Decimal(0), "Away")}
    roster = today_roster(people, facts, rows, periods)
    assert {row["name"] for row in roster["availability"]} == {"off", "not_scheduled", "Away"}
    assert {row["engineer_id"] for row in roster["missing"]} == {"d"}
    assert today_roster((), {}, {}, {}) == {"availability": (), "missing": ()}
    assert health_period(now) == {"since": now - timedelta(hours=24), "today": now.date()}


def test_log_windows_and_review_flags_are_pure_and_preserve_blocking_checks():
    today = date(2026, 10, 29)
    team = TeamFact("m", "Dublin", "Europe/Dublin", "mon_fri")
    assert log_window("drafts", team, today).start == date(2026, 10, 23)
    assert log_window("week", team, today).start == date(2026, 10, 26)
    assert log_window("today", team, today).start == today
    assert log_window("month", team, today).start == date(2026, 9, 30)
    assert log_window("all", team, today).start is None
    assert log_window("exceptions", team, today).exceptions
    for status in ("submitted", "returned", "approved"):
        assert log_window(status, team, today).status == status
    with pytest.raises(ValueError):
        log_window("unknown", team, today)
    entries = (EntryInput("case", Decimal(8), True, True, "2610290040005678"),)
    clean = ReviewFact(Decimal(8), Decimal(8), 2, 1, " ", "", entries)
    assert not review_flags(clean)
    assert not review_flags(replace(clean, total_hours=Decimal(12)))
    assert "Over 12 hours" in review_flags(replace(clean, total_hours=Decimal("12.25")))
    flags = review_flags(replace(clean, total_hours=Decimal(7), fcr_cases=3, blockers="Help needed."))
    assert {"Less than planned", "First-contact problem", "Blockers noted"} <= set(flags)
    assert any(
        "case number" in reason
        for reason in review_flags(replace(clean, entries=(replace(entries[0], case_number=""),)))
    )
