from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal as D

import pytest
from hypothesis import given
from hypothesis import strategies as st

from teamscorecard.rules.calendar import (
    is_working_day,
    planned_hours,
    team_days,
    team_today,
    week_start,
)
from teamscorecard.rules.engine import evaluate, overall, status
from teamscorecard.rules.facts import DayFact, EngineerFact, ScheduleFact, TargetFact, TeamFact
from teamscorecard.rules.validation import EntryInput, validate_day


def test_custom_calendar_and_schedule_override():
    team = TeamFact("t", "Cairo", "Africa/Cairo", "custom", ())
    e = EngineerFact("e", team)
    assert team_days(team) == frozenset(range(5))
    assert week_start(team, date(2026, 10, 29)) == date(2026, 10, 25)
    saturday = date(2026, 10, 31)
    assert not is_working_day(e, saturday)
    row = ScheduleFact(saturday, True, D("4"), "remote")
    assert is_working_day(e, saturday, row)
    assert planned_hours(e, saturday, row) == 4
    assert not is_working_day(replace(e, left_on=date(2026, 10, 30)), saturday, row)


@pytest.mark.parametrize(
    "instant, expected",
    [
        (datetime(2026, 10, 29, 20, 59, tzinfo=UTC), date(2026, 10, 29)),
        (datetime(2026, 10, 29, 21, 1, tzinfo=UTC), date(2026, 10, 29)),
        (datetime(2026, 10, 29, 22, 1, tzinfo=UTC), date(2026, 10, 30)),
    ],
)
def test_cairo_fall_back(instant, expected):
    assert team_today(TeamFact("t", "Cairo", "Africa/Cairo"), instant) == expected


def test_final_only_and_weekend_hours():
    team = TeamFact("t", "", "UTC")
    e = EngineerFact("e", team)
    days = (
        DayFact(
            "e",
            date(2026, 10, 25),
            True,
            D(8),
            "submitted",
            True,
            True,
            cases_resolved=2,
            backlog=3,
            hours_total=D(8),
            hours_productive=D(6),
        ),
        DayFact("e", date(2026, 10, 26), True, D(8), "draft", False, True),
        DayFact(
            "e",
            date(2026, 10, 30),
            False,
            D(0),
            "approved",
            True,
            False,
            cases_resolved=1,
            backlog=7,
            hours_total=D(2),
            hours_productive=D(2),
        ),
    )
    result = evaluate(e, days, (), (), date(2026, 10, 25), date(2026, 10, 31))
    assert result.values["compliance"] == 50
    assert result.values["utilization"] == 50
    assert result.values["cases_resolved"] == 3
    assert result.values["open_backlog"] == 7
    assert result.totals["logged_hours"] == 10
    foreign = replace(days[-1], engineer_id="peer", backlog=99, cases_resolved=99)
    assert evaluate(e, (foreign, *reversed(days)), (), (), date(2026, 10, 25), date(2026, 10, 31)) == result


@given(st.decimals(min_value=0, max_value=200, allow_nan=False, allow_infinity=False))
def test_status_monotonic(value):
    target = TargetFact("utilization", "team", "t", D(75), D(70), D(60))
    ranks = {"needs_support": 2, "watch": 1, "on_track": 0}
    assert ranks[status(value + 1, target)] <= ranks[status(value, target)]
    assert overall(["on_track", "watch", "needs_support"]) == "needs_support"


def test_validation_blocks_private_data_and_limits():
    entry = EntryInput("c", D("16.25"), True, True, case_number="123456")
    result = validate_day([entry], 1, 2, "customer@example.com", "", submit=True)
    assert len(result.errors) >= 3
    assert validate_day([], 0, 0, "", "", submit=True).errors
    assert validate_day([EntryInput("c", D("1"), True, True)], 0, 0, "", "").warnings
