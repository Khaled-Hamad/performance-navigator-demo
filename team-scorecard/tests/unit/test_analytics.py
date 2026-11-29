from dataclasses import replace
from datetime import date
from decimal import Decimal as D

import pytest

from teamscorecard.rules.analytics import (
    LogFact,
    case_summary,
    category_hours,
    compliance_analysis,
    escalation_workloads,
    overview_cards,
    pareto,
    quality,
    share_band,
    summary,
    time_analysis,
)
from teamscorecard.rules.calendar import analytics_schedule_window, analytics_windows
from teamscorecard.rules.display import metric
from teamscorecard.rules.engine import daily_utilization, evaluate
from teamscorecard.rules.facts import (
    DayFact,
    EngineerFact,
    EscalationFact,
    ReminderFact,
    ScheduleFact,
    SkillDefinitionFact,
    SkillFact,
    TargetFact,
    TeamFact,
)
from teamscorecard.rules.workforce import schedule_analysis, skill_analysis


def test_skill_analysis_missing_ratings_known_targets_coverage_growth_and_scope():
    engineers = tuple(EngineerFact(key, TeamFact("t", "", "UTC"), name=key) for key in ("e", "peer"))
    skills = (
        SkillDefinitionFact("a", "Skill A", "Area", True, 2),
        SkillDefinitionFact("b", "Skill B", "Area", False, 1),
        SkillDefinitionFact("c", "Skill C", "Area", False, None),
    )
    first = SkillFact(
        "e",
        "e",
        self_level=4,
        validated_level=3,
        target_level=4,
        wants_to_grow=True,
        skill_name="Skill A",
        skill_id="a",
        development_action="Pair with specialist",
    )
    ratings = (
        first,
        replace(first, engineer_id="peer", name="peer", self_level=None, target_level=3, wants_to_grow=False),
        SkillFact("e", "e", validated_level=0, wants_to_grow=True, skill_name="Skill B", skill_id="b"),
        SkillFact("peer", "peer", validated_level=3, skill_name="Skill B", skill_id="b"),
        replace(first, engineer_id="outside"),
        replace(first, skill_id="excluded"),
    )
    data = skill_analysis(engineers, skills, ratings)
    assert data["single_points"] == data["skills_below_minimum"] == data["ratings_pending"] == 1
    assert data["coverage_percent"] == D("66.666667") and data["average_gap"] == D("0.5")
    assert data["skill_matrix"][0]["cells"][1]["value"] == 0
    assert data["skill_matrix"][0]["cells"][2]["value"] is None
    assert (
        len(data["skill_gaps"]) == 1 and data["skill_gaps"][0]["development_action"] == "Pair with specialist"
    )
    assert len(data["growth_wishes"]) == 2 and data["growth_wishes"][1]["gap"] is None
    empty = skill_analysis((), (), ())
    assert empty["average_gap"] is None and empty["coverage_percent"] is None
    assert empty["skill_matrix"] == empty["skill_gaps"] == empty["growth_wishes"] == ()
    assert metric(D("0.5"), "average_gap") == "0.5"


def test_schedule_window_availability_denominators_estimates_and_historical_employment():
    day, off = date(2026, 10, 29), date(2026, 10, 30)
    team = TeamFact("t", "", "UTC", min_staffing=2)
    window = analytics_schedule_window(day)
    assert (window["start"], window["end"]) == (date(2026, 10, 25), date(2026, 11, 7))
    assert analytics_schedule_window(day, replace(team, work_week="mon_fri"))["start"] == date(2026, 10, 26)
    assert analytics_schedule_window(day, anchor=date(2026, 10, 18))["start"] == date(2026, 10, 18)
    for first, last in (
        (date(2026, 9, 1), day),
        (day, date(2026, 11, 9)),
        (off, day),
    ):
        with pytest.raises(ValueError):
            analytics_schedule_window(day, start=first, end=last)
    engineers = (
        EngineerFact("office", team, name="Office"),
        EngineerFact("away", team, name="Away"),
        EngineerFact("leaver", team, name="Leaver", active=False, left_on=day),
    )
    rows = {
        ("office", day): ScheduleFact(day, True, D(8), "remote"),
        ("away", day): ScheduleFact(day, False, D(0), "sick_leave"),
    }
    data = schedule_analysis(engineers, (day, off), rows)
    assert data["staffing_days"][0]["available"] == 2 and data["staffing_days"][0]["active"] == 3
    assert data["average_availability"] == D("66.666667") and data["days_below_minimum"] == 0
    assert data["staffing_days"][0]["estimate"] is True and data["staffing_days"][1]["percent"] is None
    assert data["schedule_matrix"][2]["cells"][1]["label"] == "off"
    filtered = schedule_analysis(engineers, (day, off), rows, "away")
    assert len(filtered["schedule_matrix"]) == 1 and filtered["schedule_matrix"][0]["engineer_id"] == "away"
    assert filtered["average_availability"] == data["average_availability"]
    explicit = schedule_analysis(engineers[:2], (day,), rows)
    assert explicit["staffing_days"][0]["estimate"] is False and explicit["days_below_minimum"] == 1
    assert schedule_analysis((), (day,), {})["average_availability"] is None


def test_compliance_analysis_keeps_messages_distinct_from_reminded_engineer_days():
    first, last, day = date(2026, 10, 18), date(2026, 10, 24), date(2026, 10, 22)
    engineers = (
        EngineerFact("e", TeamFact("t", "", "UTC"), name="Engineer"),
        EngineerFact("peer", TeamFact("t", "", "UTC"), name="Peer"),
    )
    targets = (TargetFact("compliance", "team", "t", D(100), D(90), D(80)),)
    final = DayFact("e", day, True, D(8), "submitted", True, True)
    draft = replace(final, date=date(2026, 10, 21), log_status="draft", is_final=False)
    score = evaluate(engineers[0], (final, draft), targets, (), first, last)
    empty = evaluate(engineers[1], (), targets, (), first, last)
    logs = (
        LogFact("e", day, "submitted", D(13), D(0), True, 0),
        LogFact("e", draft.date, "draft", D(8), D(6), True, 1),
        LogFact("peer", date(2026, 10, 23), "returned", D(6), D(6), False, 1),
        LogFact("e", date(2026, 9, 1), "approved", D(8), D(8), True, 1),
    )
    daily = ReminderFact("e", day, "daily", "sent")
    reminders = (
        daily,
        daily,
        replace(daily, reminder_type="catch_up"),
        replace(daily, engineer_id="peer", date=date(2026, 10, 23)),
        replace(daily, reminder_type="weekly"),
        replace(daily, result="failed"),
        replace(daily, date=date(2026, 9, 1)),
    )
    result = compliance_analysis(
        engineers,
        (score, empty),
        ((first, last, (score, empty)),),
        ((first, last), (date(2026, 10, 25), date(2026, 10, 31))),
        logs,
        reminders,
        first,
        last,
    )
    values = {row["key"]: row["value"] for row in result["quality_summary"]}
    assert len(values) == 8 and values["compliance"] == values["reminded_completed"] == 50
    assert values["reminders_sent"] == 5
    assert (
        values["drafts"]
        == values["returned"]
        == values["long_days"]
        == values["zero_productive"]
        == values["no_entries"]
        == 1
    )
    cell = result["compliance_matrix"][0]["cells"][0]
    assert cell["value"] == 50 and cell["status"] == "needs_support"
    assert result["compliance_matrix"][1]["cells"][0]["value"] is None
    trend = result["reminder_trends"][0]
    assert trend["messages_sent"] == 5 and trend["logs_completed"] == 1
    assert trend["reminded_days"] == 2 and trend["reminded_final_days"] == 1 and trend["completed_pct"] == 50
    assert result["reminder_trends"][1]["completed_pct"] is None
    assert [row["status"] for row in result["outstanding_logs"]] == ["draft", "returned"]
    assert any(
        row["productive_hours"] == 0 and "Zero productive" in row["reasons"] for row in result["anomalies"]
    )
    empty_result = compliance_analysis((), (), (), ((first, last),), (), (), first, last)
    assert empty_result["compliance_matrix"] == empty_result["outstanding_logs"] == ()
    assert empty_result["quality"]["reminded_completed_pct"] is None


def test_case_summary_flow_colours_ratios_and_distinct_escalation_workloads():
    engineer = EngineerFact("e", TeamFact("t", "", "UTC"))
    day = date(2026, 10, 29)
    for new, resolved, expected in ((1, 2, "on_track"), (2, 2, None), (3, 2, "watch"), (0, 0, None)):
        fact = DayFact(
            "e",
            day,
            True,
            D(8),
            "approved",
            True,
            True,
            new_cases=new,
            cases_resolved=resolved,
            hours_case_work=D(4),
            fcr_cases=1 if resolved else 0,
            backlog=3,
        )
        score = evaluate(engineer, (fact,), (), (), day, day)
        rows = {row["key"]: row for row in case_summary((score,))}
        assert len(rows) == 7 and rows["net_flow"]["value"] == new - resolved
        assert rows["net_flow"]["status"] == expected
        assert rows["aht"]["value"] == (2 if resolved else None)
        assert rows["fcr"]["value"] == (50 if resolved else None)
    assert case_summary(())[0]["value"] == 0
    entries = (
        EscalationFact("Queue A", "123456789", D(1)),
        EscalationFact("Queue A", "123456789", D(2)),
        EscalationFact("Queue A", "", D("0.5")),
        EscalationFact("Queue B", "123456789", D(1)),
    )
    assert escalation_workloads(entries) == (
        {"workload": "Queue A", "hours": D("3.5"), "distinct_cases": 1, "unidentified_entries": 1},
        {"workload": "Queue B", "hours": D(1), "distinct_cases": 1, "unidentified_entries": 0},
    )
    assert escalation_workloads(tuple(reversed(entries))) == escalation_workloads(entries)
    assert escalation_workloads(()) == ()


def test_analytics_windows_compare_same_span_and_keep_complete_trends_independent():
    today = date(2026, 10, 29)
    windows = analytics_windows(today, date(2026, 10, 25), 2)
    assert (windows["start"], windows["end"]) == (date(2026, 10, 18), today)
    assert (windows["previous_start"], windows["previous_end"]) == (date(2026, 10, 4), date(2026, 10, 17))
    assert len(windows["trend_weeks"]) == 8 and windows["trend_weeks"][-1] == (
        date(2026, 10, 18),
        date(2026, 10, 24),
    )
    historical = analytics_windows(today, date(2026, 8, 2))
    assert historical["trend_weeks"] == windows["trend_weeks"]
    assert historical["load_start"] == date(2026, 7, 26)


def test_overview_team_goals_ignore_individual_overrides_and_backlog_status_is_per_engineer():
    day = date(2026, 10, 29)
    engineers = tuple(EngineerFact(key, TeamFact("t" + key, "", "UTC")) for key in ("1", "2"))
    targets = (
        TargetFact("cases_resolved", "team", "t1", D(20), D(15), D(10)),
        TargetFact("cases_resolved", "team", "t2", D(40), D(30), D(20)),
        TargetFact("cases_resolved", "engineer", "1", D(1000), D(900), D(800)),
        *[
            TargetFact("open_backlog", "team", e.team.id, D(10), D(12), D(15), "lower_is_better")
            for e in engineers
        ],
    )
    scores = tuple(
        evaluate(
            e,
            (
                DayFact(
                    e.id,
                    day,
                    True,
                    D(8),
                    "submitted",
                    True,
                    True,
                    cases_resolved=5,
                    backlog=10,
                    hours_total=D(8),
                    hours_productive=D(8),
                ),
            ),
            targets,
            (),
            day,
            day,
        )
        for e in engineers
    )
    prior = tuple(evaluate(e, (), targets, (), day, day) for e in engineers)
    rows = overview_cards(engineers, scores, prior, targets, day, day)
    cards = {row["key"]: row for row in rows}
    assert cards["cases_resolved"]["target"] == 6 and cards["cases_resolved"]["change"] == 10
    assert cards["cases_resolved"]["status"] == "on_track"
    assert cards["open_backlog"]["value"] == 20 and cards["open_backlog"]["status"] == "on_track"
    assert cards["utilization"]["previous"] is None and cards["utilization"]["change"] is None
    assert (
        overview_cards(tuple(reversed(engineers)), tuple(reversed(scores)), prior, targets, day, day) == rows
    )
    empty = overview_cards((), (), (), (), day, day)
    assert all(row["target"] is None and row["status"] is None for row in empty)


def test_data_quality_anomalies_and_reminder_completion():
    day = date(2026, 10, 29)
    row = LogFact("engineer", day, "submitted", D(13), D(0), True, 0)
    logs = (
        row,
        replace(row, engineer_id="draft", status="draft"),
        replace(row, engineer_id="returned", status="returned"),
        replace(row, engineer_id="off", is_working=False, entry_count=1, total_hours=D(0)),
    )
    result = quality(logs, frozenset({("engineer", day), ("draft", day)}))
    assert result["drafts"] == result["returned"] == result["zero_productive"] == result["no_entries"] == 1
    assert result["long_days"] == 3 and result["reminded_completed_pct"] == 50
    assert quality((), frozenset())["reminded_completed_pct"] is None


def test_nonproductive_pareto_and_summary_parity():
    engineer = EngineerFact("e", TeamFact("t", "", "UTC"))
    day = date(2026, 10, 29)
    fact = DayFact(
        "e",
        day,
        True,
        D(8),
        "submitted",
        True,
        True,
        hours_total=D(8),
        hours_productive=D(6),
        hours_by_category={"Cases": D(6), "Admin": D(2)},
    )
    score = evaluate(engineer, (fact,), (), (), day, day)
    totals = summary((score,))
    assert totals["nonproductive_hours"] == 2 and totals["nonproductive_share"] == 25
    hours = category_hours((score, score))
    assert hours == {"Cases": D(12), "Admin": D(4)}
    assert pareto(hours, frozenset({"Cases"}))[0]["cumulative_pct"] == 100
    assert pareto({}, frozenset()) == ()
    assert daily_utilization(D(6), D(8)) == D("75.0")
    assert daily_utilization(D(6), D(0)) == 0


def test_time_matrix_uses_final_logged_denominator_and_all_share_bands():
    day = date(2026, 10, 29)
    engineers = tuple(EngineerFact(str(n), TeamFact("t", "", "UTC"), name=f"Engineer {n}") for n in range(4))
    allocations = ({"A": D(1), "B": D(3)}, {"A": D(2), "B": D(2)}, {"C": D(4)}, {})
    scores = tuple(
        evaluate(
            e,
            (
                DayFact(
                    e.id,
                    day,
                    True,
                    D(8),
                    "submitted",
                    True,
                    True,
                    hours_total=sum(hours.values(), D(0)),
                    hours_productive=D(2) if hours else D(0),
                    hours_by_category=hours,
                ),
            ),
            (),
            (),
            day,
            day,
        )
        for e, hours in zip(engineers, allocations, strict=True)
    )
    data = time_analysis(engineers, scores)
    assert data["time_categories"] == ("A", "B", "C")
    assert [cell["band"] for cell in data["time_matrix"][0]["cells"]] == [1, 3, 0]
    assert data["time_matrix"][1]["cells"][0]["share"] == 50
    assert data["time_matrix"][2]["cells"][2]["band"] == 4
    assert all(cell["share"] is None for cell in data["time_matrix"][3]["cells"])
    assert data["nonproductive_by_engineer"][0]["share"] == 50
    assert [share_band(value) for value in (None, D(0), D(25), D(26), D(50), D(51), D(75), D(100))] == [
        0,
        0,
        1,
        2,
        2,
        3,
        3,
        4,
    ]
    assert time_analysis((), ())["time_matrix"] == ()
