from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal as D
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from teamscorecard.rules.calendar import (
    analytics_week,
    dates,
    day_plan,
    first_working_day_of_week,
    is_full_holiday,
    is_team_working_day,
    is_working_day,
    last_working_day_of_week,
    month_shift,
    period,
    planned_hours,
    team_days,
    team_today,
    team_working_days_in_month,
    week_start,
)
from teamscorecard.rules.engine import aggregate, evaluate, resolve_target, status
from teamscorecard.rules.facts import (
    DayFact,
    EngineerFact,
    HolidayFact,
    QualityFact,
    ScheduleFact,
    TargetFact,
    TeamFact,
)
from teamscorecard.rules.jobs import alert_reasons, schedule_slot
from teamscorecard.rules.validation import (
    EntryInput,
    editable_date,
    quarter_hours,
    validate_day,
    validate_text,
)

TEAM = TeamFact("t", " Cairo ", "Africa/Cairo")
PERSON = EngineerFact("e", TEAM, "role")
DAY = date(2026, 10, 29)


@given(
    st.sampled_from(["Africa/Cairo", "Europe/Dublin"]),
    st.integers(1, 127),
    st.sampled_from([1, 4, 7, 10]),
    st.integers(0, 127),
)
def test_quarter_scheduler_custom_calendars_full_and_half_holidays(zone, working_mask, month, holiday_mask):
    working_days = {day for day in range(7) if working_mask & (1 << day)}
    holidays = {day for day in range(1, 8) if holiday_mask & (1 << (day - 1))}
    team = replace(
        TEAM,
        time_zone=zone,
        work_week="custom",
        working_days=tuple(sorted(working_days)),
        holidays=tuple(HolidayFact(date(2026, month, day), "cairo") for day in holidays)
        + (HolidayFact(date(2026, month, 10), "CAIRO", half_day=True),),
    )
    eligible = [
        date(2026, month, day)
        for day in range(1, 17)
        if (date(2026, month, day).weekday() + 1) % 7 in working_days and day not in holidays
    ]
    first = next((day for day in eligible if day.day <= 7), None)
    manager = next((day for day in eligible if day.day >= 10), None)
    for day in range(1, 17):
        selected = date(2026, month, day)
        expected = (
            ("engineers", "queued")
            if selected == first
            else (("managers", "queued") if selected == manager else None)
        )
        instant = datetime.combine(selected, time(9), ZoneInfo(zone)).astimezone(UTC)
        assert schedule_slot("F9", team, instant, time(9)) == expected
        if expected:
            assert schedule_slot("F9", team, instant - timedelta(minutes=1), time(9)) is None


@given(st.integers(1, 24), st.integers(0, 24))
def test_capacity_and_ratio_properties(due_count, final_count):
    final_count = min(final_count, due_count)
    rows = tuple(
        DayFact(
            "e",
            DAY - timedelta(days=i),
            True,
            D(8),
            "submitted" if i < final_count else None,
            i < final_count,
            True,
            hours_productive=D(6),
        )
        for i in range(due_count)
    )
    result = evaluate(PERSON, rows, (), (), DAY - timedelta(days=30), DAY)
    assert 0 <= result.values["compliance"] <= 100
    assert (result.values["utilization"] is None) == (result.totals["capacity_hours"] == 0)
    assert result.values["fcr"] is None and result.values["aht"] is None


@pytest.mark.parametrize("mask", [(), (2, 3, 4, 5, 6), (0,), tuple(range(7))])
def test_masks_holidays_and_month_factor(mask):
    team = replace(
        TEAM,
        work_week="custom",
        working_days=mask,
        holidays=(HolidayFact(date(2026, 10, 6), " cAiRo "), HolidayFact(DAY, "Cairo", True)),
    )
    assert is_full_holiday(team, date(2026, 10, 6))
    assert not is_full_holiday(team, DAY)
    person = replace(PERSON, team=team)
    rows = tuple(
        DayFact("e", day, True, D(8), "approved", True, True)
        for day in dates(date(2026, 10, 1), date(2026, 10, 31))
        if is_team_working_day(team, day)
    )
    target = TargetFact("training_hours", "team", "t", D(8), D(6), D(4))
    result = evaluate(person, rows, (target,), (), date(2026, 10, 1), date(2026, 10, 31))
    assert abs(result.detail["training_hours"]["factor"] - 1) < D("1e-25")
    assert team_working_days_in_month(team, 2026, 10) == len(rows)


def test_precedence_zero_and_employment():
    day = date(2026, 10, 25)
    row = ScheduleFact(day, True, D(0), "on_call")
    assert day_plan(PERSON, day, row, D(5)) == (True, D(0))
    assert day_plan(PERSON, day, replace(row, is_working=False), D(5)) == (False, D(0))
    assert day_plan(PERSON, day, replace(row, planned_hours=None), D(5)) == (True, D(5))
    assert planned_hours(PERSON, day, row, D(5)) == 0
    assert planned_hours(PERSON, day, None, D(5)) == 5
    assert planned_hours(replace(PERSON, capacity_hours=D(7)), day) == 7
    assert planned_hours(replace(PERSON, team=replace(TEAM, standard_hours=None)), day) == 8
    assert planned_hours(PERSON, date(2026, 10, 30)) == 0
    bounded = replace(PERSON, start_date=day, left_on=DAY)
    assert is_working_day(bounded, day) and is_working_day(bounded, DAY)
    assert not is_working_day(bounded, day - timedelta(days=1), row)
    with pytest.raises(ValueError):
        team_today(TEAM, datetime(2026, 10, 29))
    dublin = replace(TEAM, time_zone="Europe/Dublin", work_week="mon_fri")
    assert week_start(dublin, DAY) == date(2026, 10, 26)
    assert team_days(dublin) == frozenset(range(1, 6))
    for hour in (0, 1, 2):
        assert team_today(dublin, datetime(2026, 10, 25, hour, tzinfo=UTC)) == date(2026, 10, 25)
    assert analytics_week(DAY) == date(2026, 10, 25)
    assert period(TEAM, DAY) == (date(2026, 10, 18), date(2026, 10, 24))
    assert period(TEAM, DAY, "month") == (date(2026, 10, 1), DAY)
    with pytest.raises(ValueError):
        period(TEAM, DAY, "year")
    with pytest.raises(ValueError):
        period(TEAM, DAY, anchor=DAY + timedelta(days=1))
    assert month_shift(DAY, 3) == date(2027, 1, 1)


def test_latest_quality_no_older_field_fallback_and_target_averaging():
    targets = (
        TargetFact("csat", "team", "t", D(90), D(80), D(70), effective_from=date(2026, 1, 1)),
        TargetFact("csat", "team", "t", D(80), D(70), D(60), effective_from=date(2026, 10, 1)),
    )
    assert resolve_target(PERSON, "csat", targets, date(2026, 10, 1), DAY).target == 85
    quality = (
        QualityFact("e", date(2026, 9, 1), D(95), D(90)),
        QualityFact("e", date(2026, 10, 1), None, D(91)),
        QualityFact("other", date(2026, 10, 1), D(1), D(1)),
    )
    result = evaluate(PERSON, (), targets, quality, date(2026, 10, 1), DAY)
    assert result.values["csat"] is None
    assert result.values["quality_audit"] == 91
    assert status(D(90), targets[0], has_due=False) == "on_track"
    lower = replace(targets[0], kpi="aht", direction="lower_is_better")
    assert [status(D(n), lower) for n in (1, 75, 85)] == ["on_track", "needs_support", "needs_support"]
    assert status(None, lower) is None and status(D(90), None) is None
    assert status(D(90), lower, has_due=False) is None
    assert aggregate(())["utilization"] is None


@pytest.mark.parametrize("kind", ["F1", "F2", "F3", "F4", "F5", "F6", "F9", "F10"])
def test_job_slots(kind):
    at = time(7)
    first = first_working_day_of_week(TEAM, DAY)
    last = last_working_day_of_week(TEAM, DAY)
    assert first == date(2026, 10, 25) and last == DAY
    selected = last if kind == "F4" else date(2026, 10, 1) if kind == "F9" else first
    zone = __import__("zoneinfo").ZoneInfo(TEAM.time_zone)
    assert schedule_slot(kind, TEAM, datetime.combine(selected, time(6), zone), at) is None
    assert schedule_slot(kind, TEAM, datetime.combine(selected, time(7), zone), at) is not None
    assert schedule_slot(kind, TEAM, datetime(2026, 10, 30, 8, tzinfo=zone), at) is None
    if kind in {"F5", "F6", "F10"}:
        assert schedule_slot(kind, TEAM, datetime.combine(DAY, time(8), zone), at) is None


def test_grace_quarter_slots_and_all_holiday_week():
    zone = __import__("zoneinfo").ZoneInfo(TEAM.time_zone)
    assert schedule_slot("F1", TEAM, datetime.combine(DAY, time(13), zone), time(7)) == ("daily", "skipped")
    assert schedule_slot("F2", TEAM, datetime.combine(DAY, time(18), zone), time(15, 30)) == (
        "daily",
        "skipped",
    )
    assert schedule_slot("F9", TEAM, datetime(2026, 10, 11, 9, tzinfo=zone), time(9)) == (
        "managers",
        "queued",
    )
    assert schedule_slot("F9", TEAM, datetime.combine(DAY, time(9), zone), time(9)) is None
    assert schedule_slot("F9", TEAM, datetime(2026, 11, 1, 9, tzinfo=zone), time(9)) is None
    holiday_team = replace(
        TEAM, holidays=tuple(HolidayFact(day, "Cairo") for day in dates(date(2026, 10, 25), DAY))
    )
    assert first_working_day_of_week(holiday_team, DAY) is None
    assert last_working_day_of_week(holiday_team, DAY) is None
    history = tuple(
        {"week_start": day.isoformat(), "utilization": D(50), "backlog": D(21), "compliance": D(84)}
        for day in [date(2026, 10, 18), date(2026, 10, 11), date(2026, 10, 4)]
    )
    assert len(alert_reasons(history, D(60), D(20))) == 3
    assert any(
        "above" in r for r in alert_reasons(tuple({**r, "utilization": D(95)} for r in history), D(60), D(20))
    )
    assert not alert_reasons((), D(60), D(20))


def test_text_and_quarter_edge_cases():
    assert quarter_hours(D("1.125")) == D("1.25")
    with pytest.raises(ValueError):
        quarter_hours(D("NaN"))
    assert validate_text("x" * 401, 400)
    assert editable_date(DAY, DAY, 7, False)
    assert not editable_date(DAY, DAY, 7, True)
    entry = EntryInput("x", D(8), True, False)
    assert validate_day([entry, entry, entry], 0, 0, "", "").errors
    assert validate_day([entry, replace(entry, hours=D(5))], 0, 0, "", "").warnings
    assert validate_day([replace(entry, case_number="bad@email.com")], 0, 0, "", "").errors
