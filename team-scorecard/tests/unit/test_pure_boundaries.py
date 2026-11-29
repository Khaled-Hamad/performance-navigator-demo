import ast
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from teamscorecard.rules.calendar import (
    analytics_range_allowed,
    day_offset,
    instant_offset,
    schedule_state,
    week_end,
    week_offset,
    within_schedule_horizon,
)
from teamscorecard.rules.display import short_week_label
from teamscorecard.rules.facts import AlertSnapshotFact, DayFact, EngineerFact, TargetFact, TeamFact
from teamscorecard.rules.jobs import (
    alert_history_depth,
    backup_overdue,
    escalation_needed,
    missing_due_days,
    weekly_alert_reasons,
)
from teamscorecard.rules.workforce import leave_request_window

TODAY = date(2026, 10, 29)


def test_weekly_alerts_share_effective_team_targets_and_reject_missing_current_week():
    person = EngineerFact("e", TeamFact("team", "Cairo", "Africa/Cairo"), "role")
    previous = date(2026, 10, 25)
    history = tuple(
        AlertSnapshotFact(previous - timedelta(weeks=week), Decimal(49), 25, Decimal(84)) for week in range(4)
    )

    def reasons(rows=history, targets=()):
        return weekly_alert_reasons(person, rows, targets, previous, 4, 3, Decimal(90), Decimal(85))

    assert alert_history_depth(4, 3) == 4 and alert_history_depth(2, 3) == 3
    assert len(reasons()) == 3
    assert reasons(()) == () and reasons(history[1:]) == ()
    util = TargetFact("utilization", "team", "team", Decimal(90), Decimal(70), Decimal(20))
    backlog = TargetFact(
        "open_backlog", "team", "team", Decimal(10), Decimal(20), Decimal(30), "lower_is_better"
    )
    targets = (
        util,
        replace(util, red=Decimal(80)),
        replace(util, effective_to=date(2026, 10, 24), red=Decimal(1)),
        replace(util, effective_from=date(2026, 11, 1), red=Decimal(1)),
        replace(util, scope="engineer", owner_id="e", red=Decimal(1)),
        backlog,
    )
    actual = reasons(targets=targets)
    assert len(actual) == 2 and "4 weeks" in actual[0] and "compliance" in actual[1]
    assert reasons(history[:3], (util, backlog)) == ("Logging compliance below 85%.",)


@given(
    st.dates(min_value=date(2000, 1, 1), max_value=date(2090, 12, 31)),
    st.integers(-52, 52),
)
def test_calendar_offsets_preserve_exact_dates(day, weeks):
    assert week_offset(day, weeks) == day + timedelta(days=7 * weeks)
    assert day_offset(week_offset(day, weeks), -7 * weeks) == day
    assert week_end(day) == day + timedelta(days=6)


def test_instant_offsets_and_backup_deadline():
    now = datetime(2026, 10, 29, 12, tzinfo=UTC)
    assert instant_offset(now, 3) == now + timedelta(days=3)
    assert instant_offset(now, -90) == now - timedelta(days=90)
    assert instant_offset(now, hours=72) == now + timedelta(hours=72)
    assert instant_offset(now, minutes=-15) == now - timedelta(minutes=15)
    with pytest.raises(ValueError, match="aware"):
        instant_offset(now.replace(tzinfo=None), 3)
    assert backup_overdue(None, now)
    assert backup_overdue(now - timedelta(hours=26, microseconds=1), now)
    assert not backup_overdue(now - timedelta(hours=26), now)
    assert not backup_overdue(now, now)


@pytest.mark.parametrize(
    ("availability", "working"),
    [
        ("office", True),
        ("remote", True),
        ("on_call", True),
        ("training", True),
        ("annual_leave", False),
        ("sick_leave", False),
        ("comp_off", False),
        ("weekend_off", False),
    ],
)
def test_schedule_derivation_is_pure(availability, working):
    hours = Decimal("7.25")
    assert schedule_state(availability, hours) == (working, hours if working else Decimal(0))
    assert hours == Decimal("7.25")


def test_reporting_and_schedule_range_boundaries():
    for offset in (-365, 0, 365):
        assert within_schedule_horizon(TODAY + timedelta(days=offset), TODAY)
    for offset in (-366, 366):
        assert not within_schedule_horizon(TODAY + timedelta(days=offset), TODAY)
    assert analytics_range_allowed(TODAY - timedelta(days=1098), TODAY)
    assert analytics_range_allowed(TODAY, TODAY)
    assert not analytics_range_allowed(TODAY - timedelta(days=1099), TODAY)
    assert not analytics_range_allowed(TODAY + timedelta(days=1), TODAY)


@pytest.mark.parametrize(
    ("kind", "start_offset", "end_offset", "allowed"),
    [
        ("annual", 0, 0, True),
        ("annual", 365, 365, True),
        ("annual", 365, 366, False),
        ("annual", -1, 0, False),
        ("sick", -1, 0, True),
        ("casual", -2, -1, True),
        ("training", -1, 0, False),
    ],
)
def test_leave_horizon_and_backdated_exceptions(kind, start_offset, end_offset, allowed):
    assert (
        leave_request_window(
            kind,
            TODAY + timedelta(days=start_offset),
            TODAY + timedelta(days=end_offset),
            TODAY,
            365,
        )
        is allowed
    )


def test_due_day_windows_escalation_and_short_week():
    facts = tuple(
        DayFact("e", TODAY - timedelta(days=offset), True, Decimal(8), None, final, due)
        for offset, final, due in (
            (0, False, True),
            (1, False, True),
            (7, False, True),
            (8, False, True),
            (2, True, True),
            (3, False, False),
        )
    )
    missing = missing_due_days(facts, TODAY, 7)
    assert tuple(day.date for day in missing) == (TODAY - timedelta(days=1), TODAY - timedelta(days=7))
    assert not escalation_needed((), 1)
    assert not escalation_needed(missing, 3)
    assert escalation_needed(missing, 2)
    assert short_week_label(3) == "Short week: 3 working days."
    assert short_week_label(5) == ""


def calendar_math(source: str) -> bool:
    return any(
        isinstance(node, ast.ImportFrom)
        and node.module == "datetime"
        and any(name.name == "timedelta" for name in node.names)
        or isinstance(node, ast.Attribute)
        and node.attr in {"timedelta", "days", "weekday", "isoweekday", "monthrange"}
        for node in ast.walk(ast.parse(source))
    )


@pytest.mark.parametrize(
    "source",
    [
        "from datetime import timedelta as delta",
        "import datetime as dt\ncutoff = dt.timedelta(days=7)",
        "length = (end - start).days",
        "weekday = day.weekday()",
    ],
)
def test_boundary_guard_negative_controls(source):
    assert calendar_math(source)


def test_business_calendar_math_stays_in_rules():
    root = Path(__file__).resolve().parents[2] / "src" / "teamscorecard"
    # Seed offsets generate sample fixtures rather than derive application values.
    exemptions = {Path("setup") / "seed.py"}
    violations = [
        str(path.relative_to(root))
        for path in root.rglob("*.py")
        if "rules" not in path.relative_to(root).parts
        and path.relative_to(root) not in exemptions
        and calendar_math(path.read_text(encoding="utf-8"))
    ]
    assert not violations, f"Move deterministic calendar arithmetic into rules: {violations}"
