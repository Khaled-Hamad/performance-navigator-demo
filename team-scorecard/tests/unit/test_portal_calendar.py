from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from teamscorecard.rules.calendar import log_navigation, schedule_window, scorecard_navigation
from teamscorecard.rules.facts import EngineerFact, HolidayFact, LeavePeriodFact, ScheduleFact, TeamFact
from teamscorecard.rules.workforce import day_roster, leave_calendar


def test_log_navigation_has_no_future_or_outside_window_links():
    today = date(2026, 10, 29)
    assert log_navigation(today, today, 7) == {
        "previous": date(2026, 10, 28),
        "next": None,
        "today": today,
    }
    assert log_navigation(date(2026, 10, 22), today, 7)["previous"] is None
    assert log_navigation(date(2026, 10, 22), today, 7)["next"] == date(2026, 10, 23)
    for outside in (date(2026, 10, 21), date(2026, 10, 30)):
        assert log_navigation(outside, today, 7) == {"previous": None, "next": None, "today": today}
    assert log_navigation(today, today, 0)["previous"] is None
    with pytest.raises(ValueError):
        log_navigation(today, today, -1)


def test_schedule_window_is_two_weeks_and_preserves_native_week_start():
    sun = TeamFact("sun", "Cairo", "Africa/Cairo")
    mon = TeamFact("mon", "Dublin", "Europe/Dublin", "mon_fri")
    for team, start in ((sun, date(2026, 10, 25)), (mon, date(2026, 10, 26)), (None, date(2026, 10, 25))):
        window = schedule_window(team, date(2026, 10, 29))
        assert window["start"] == start
        assert len(window["days"]) == 14
        assert (window["next"] - window["previous"]).days == 28


def test_scorecard_navigation_preserves_months_native_weeks_and_analytics_end_anchor():
    team = TeamFact("m", "Dublin", "Europe/Dublin", "mon_fri")
    today = date(2026, 10, 29)
    assert scorecard_navigation(team, today, date(2026, 10, 19), date(2026, 10, 25), "week") == {
        "previous": date(2026, 10, 12),
        "next": date(2026, 10, 26),
        "latest": date(2026, 10, 19),
    }
    assert scorecard_navigation(team, today, date(2026, 10, 26), today, "week")["next"] is None
    month = scorecard_navigation(team, today, date(2026, 10, 1), today, "month")
    assert month == {"previous": date(2026, 9, 1), "next": None, "latest": date(2026, 10, 1)}
    assert scorecard_navigation(team, today, date(2026, 9, 1), date(2026, 9, 30), "month")["next"] == date(
        2026, 10, 1
    )
    assert scorecard_navigation(
        team, today, date(2026, 8, 30), date(2026, 10, 24), "week", analytics=True
    ) == {"previous": date(2026, 10, 11), "next": date(2026, 10, 25), "latest": date(2026, 10, 18)}
    with pytest.raises(ValueError):
        scorecard_navigation(team, today, today, today, "quarter")


def test_leave_month_selection_status_holidays_capacity_and_bounds():
    today = date(2026, 10, 29)
    team = TeamFact("t", "Cairo", "Africa/Cairo", holidays=(HolidayFact(date(2026, 10, 27), "Cairo"),))
    engineer = EngineerFact("e", team)
    rows = {
        date(2026, 10, 26): ScheduleFact(date(2026, 10, 26), True, Decimal(6), "remote"),
        date(2026, 10, 28): ScheduleFact(date(2026, 10, 28), False, Decimal(0), "annual_leave"),
    }
    requests = (
        LeavePeriodFact(date(2026, 10, 25), date(2026, 10, 25), "requested"),
        LeavePeriodFact(date(2026, 10, 28), date(2026, 10, 28), "approved"),
        LeavePeriodFact(date(2026, 10, 29), date(2026, 10, 29), "rejected"),
    )
    calendar = leave_calendar(engineer, today, today, 365, rows, requests)
    cells = {cell["date"]: cell for week in calendar["weeks"] for cell in week if cell is not None}
    assert cells[date(2026, 10, 25)]["request_status"] == "requested"
    assert not cells[date(2026, 10, 25)]["selectable"]
    assert cells[date(2026, 10, 26)]["availability"] == "remote"
    assert cells[date(2026, 10, 26)]["planned_hours"] == 6
    assert cells[date(2026, 10, 27)]["availability"] == "public_holiday"
    assert cells[date(2026, 10, 28)]["request_status"] == "approved"
    assert cells[date(2026, 10, 29)]["request_status"] == ""
    assert cells[date(2026, 10, 30)]["availability"] == "off"
    assert calendar["weekdays"] == ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")
    last = leave_calendar(engineer, date(2027, 10, 1), today, 365, {}, ())
    assert last["next"] is None
    assert any(
        not cell["selectable"]
        for week in last["weeks"]
        for cell in week
        if cell and cell["date"] > date(2027, 10, 29)
    )
    first = leave_calendar(engineer, date(2025, 10, 1), today, 365, {}, ())
    assert first["previous"] is None
    for invalid in (date(2025, 9, 1), date(2027, 11, 1)):
        with pytest.raises(ValueError):
            leave_calendar(engineer, invalid, today, 365, {}, ())
    with pytest.raises(ValueError):
        leave_calendar(engineer, today, today, -1, {}, ())
    monday = TeamFact("m", "Dublin", "Europe/Dublin", "mon_fri")
    assert leave_calendar(EngineerFact("m", monday), today, today, 365, {}, ())["weekdays"][0] == "Mon"


def test_roster_groups_masked_facts_without_exposing_reasons_or_leavers():
    day = date(2026, 10, 29)
    team = TeamFact("t", "Cairo", "Africa/Cairo")
    person = EngineerFact("working", team, name="Working fixture")
    people = (
        person,
        replace(person, id="away", name="Away fixture"),
        replace(person, id="off", name="Off fixture"),
        replace(person, id="inactive", active=False),
        replace(person, id="left", left_on=date(2026, 10, 28)),
    )
    rows = {
        ("away", day): ScheduleFact(day, False, Decimal(0), "Away"),
        ("off", day): ScheduleFact(day, False, Decimal(0), "off"),
    }
    roster = day_roster(people, day, rows)
    assert [row["engineer_id"] for row in roster["working"]] == ["working"]
    assert [row["engineer_id"] for row in roster["away"]] == ["away"]
    assert [row["engineer_id"] for row in roster["off"]] == ["off"]
    assert roster["away"][0]["availability"] == "Away"
