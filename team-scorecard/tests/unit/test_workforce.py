from dataclasses import replace
from datetime import UTC, date, datetime, time
from decimal import Decimal as D

import pytest

from teamscorecard.rules.facts import (
    CertificationFact,
    EngineerFact,
    EvidenceFact,
    RenewalFact,
    RenewalPersonFact,
    RequirementFact,
    ScheduleFact,
    SkillFact,
    TeamFact,
    WeeklyStatusFact,
)
from teamscorecard.rules.jobs import alert_reasons, schedule_slot
from teamscorecard.rules.validation import EntryInput, validate_day
from teamscorecard.rules.workforce import (
    candidate,
    certification_dashboard,
    coverage,
    current_cycle,
    leave_impact,
    next_level,
    pending_validation,
    quarterly_record,
    readiness,
    review_due,
    t_shape,
)


def test_renewal_dashboard_distinct_coverage_inclusive_expiry_and_urgency_boundaries():
    from datetime import timedelta

    today = date(2026, 10, 29)
    people = (
        RenewalPersonFact("e1", "First", "Team A"),
        RenewalPersonFact("e2", "Second", "Team A"),
        RenewalPersonFact("e3", "Uncertified", "Team B"),
    )
    base = RenewalFact(
        "a", "e1", "A", "Fictional certificate", "fundamentals", "Track A", "earned", None, True, True
    )
    certs = (
        base,
        replace(base, id="b", exam_code="B", tier="associate", renewal_due=today, exam_retiring=False),
        replace(
            base,
            id="c",
            engineer_id="e2",
            exam_code="C",
            tier="expert",
            track="Track B",
            renewal_due=today + timedelta(days=31),
        ),
        replace(
            base,
            id="d",
            engineer_id="e2",
            exam_code="D",
            tier="specialty",
            renewal_due=today + timedelta(days=61),
        ),
        replace(
            base,
            id="e",
            engineer_id="e2",
            exam_code="E",
            tier="other",
            renewal_due=today + timedelta(days=90),
        ),
        replace(
            base,
            id="f",
            engineer_id="e2",
            exam_code="F",
            renewal_due=today + timedelta(days=91),
            exam_retiring=False,
        ),
        replace(base, id="g", exam_code="G", renewal_due=today - timedelta(days=1)),
        replace(base, id="h", exam_code="H", status="expired", renewal_due=today - timedelta(days=2)),
        replace(
            base,
            id="i",
            exam_code="I",
            status="planned",
            track="Track C",
            renewal_due=today - timedelta(days=3),
        ),
    )
    tiers = ("fundamentals", "associate", "expert", "specialty", "other")
    report = certification_dashboard(people, certs, today, tiers)
    assert report["active_count"] == 6 and report["certified_percent"] == D("66.666667")
    assert report["overdue"] == 2 and report["partner_engineers"] == 2
    assert [row["days"] for row in report["due"]] == [0, 31, 61, 90]
    assert [row["urgency"] for row in report["due"]] == ["needs_support", "watch", "on_track", "on_track"]
    assert report["coverage"] == (
        {"track": "Track A", "engineers": 2, "percent": D("66.666667")},
        {"track": "Track B", "engineers": 1, "percent": D("33.333333")},
        {"track": "Track C", "engineers": 0, "percent": D("0")},
    )
    assert all(count == 0 for count in report["tiers"][1]["counts"].values())
    assert {row["cert"].exam_code for row in report["retiring"]} == {"A", "C", "D", "E"}
    assert certification_dashboard(people, tuple(reversed(certs)), today, tiers) == report
    assert certification_dashboard((), (), today, tiers)["certified_percent"] is None
    with pytest.raises(ValueError, match="window"):
        certification_dashboard(people, certs, today, tiers, -1)
    with pytest.raises(ValueError, match="authorized"):
        certification_dashboard((), certs, today, tiers)


def test_skill_review_and_coverage_candidates():
    day = date(2026, 10, 29)
    row = SkillFact("e", "First", 2, 2, 4, True, day, date(2026, 7, 1))
    assert pending_validation(row) and not review_due(row, day)
    assert review_due(replace(row, assessed_on=None), day)
    assert review_due(replace(row, assessed_on=date(2026, 9, 30)), day)
    assert pending_validation(replace(row, validated_on=None))
    assert not pending_validation(replace(row, self_level=None))
    assert not pending_validation(replace(row, assessed_on=None, validated_on=day))
    proficient = replace(row, engineer_id="p", validated_level=3)
    second = replace(row, engineer_id="s", name="Second", wants_to_grow=False)
    result = coverage((second, proficient, row), minimum=2)
    assert result["proficient"] == 1 and result["single_point_of_failure"] and result["below_minimum"]
    assert result["next_in_line"] == (row, second)
    assert not coverage((proficient, proficient), minimum=2)["below_minimum"]


def test_promotion_readiness_and_certificate_expiry():
    today = date(2026, 10, 29)
    requirements = (
        RequirementFact("cert", "Certification", "l2", "certification", True, ("AZ-104",)),
        RequirementFact("story", "Story", "l2", "coaching", True),
        RequirementFact("extra", "Optional", "l2", "coaching", False),
        RequirementFact("other", "Other level", "l3", "coaching", True),
    )
    evidence = (EvidenceFact("story", "accepted", "2026-H2"),)
    certs = (CertificationFact("az-104", "earned", today),)
    result = readiness("l1", requirements, certs, evidence, today)
    assert result["percent"] == 100 and len(result["checklist"]) == 3
    expired = (replace(certs[0], renewal_due=date(2026, 10, 28)),)
    assert readiness("l1", requirements, expired, evidence, today)["percent"] == 50
    assert readiness("l1", requirements, (replace(certs[0], renewal_due=None),), (), today)["percent"] == 50
    assert readiness("l3", requirements, certs, evidence, today)["percent"] is None
    assert candidate("l1", "2026-H2", evidence) and not candidate("l3", "2026-H2", evidence)
    assert not candidate("l1", "2027-H1", evidence)
    assert next_level("") == "l1" and next_level("l3") is None
    assert current_cycle(today) == "2026-H2" and current_cycle(date(2026, 1, 1)) == "2026-H1"


def test_remaining_scheduler_alert_and_nonproductive_branches():
    assert (
        schedule_slot("F4", TeamFact("t", "", "UTC"), datetime(2026, 10, 28, 12, tzinfo=UTC), time(12))
        is None
    )
    assert alert_reasons((), D(60), D(15)) == ()
    history = tuple(
        {"week_start": day, "utilization": "95", "backlog": None, "compliance": None}
        for day in ("2026-10-25", "2026-10-18", "2026-10-11")
    )
    assert len(alert_reasons(history, D(60), D(15))) == 1
    result = validate_day([EntryInput("admin", D(2), False, False)], 0, 0, "", "", True)
    assert not result.errors and result.productive == 0 and result.total == 2


def test_t_shape_uses_highest_validated_not_average_and_keeps_empty_areas():
    day = date(2026, 10, 29)
    ratings = (
        SkillFact(
            "e",
            "Engineer",
            4,
            3,
            4,
            assessed_on=day,
            validated_on=date(2026, 7, 1),
            area="Depth",
            critical=True,
        ),
        SkillFact("e", "Engineer", 1, 1, 1, assessed_on=day, validated_on=day, area="Depth"),
        SkillFact("e", "Engineer", 0, 0, 0, assessed_on=day, validated_on=day, area="Breadth"),
    )
    shape = t_shape(ratings, ("Depth", "Breadth", "Empty"))
    assert tuple(row["area"] for row in shape) == ("Breadth", "Depth", "Empty")
    assert shape[0]["validated_level"] == 0 and shape[0]["unvalidated_self"] is None
    assert shape[1]["validated_level"] == 3 and shape[1]["unvalidated_self"] == 4
    assert shape[1]["target_level"] == 4 and shape[1]["critical_gaps"] == 1
    assert shape[2]["validated_level"] is None and shape[2]["critical_gaps"] == 0
    assert t_shape(()) == ()
    assert t_shape(tuple(reversed(ratings)), ("Depth", "Breadth", "Empty")) == shape


def test_quarter_record_preserves_unscored_blank_and_denominator():
    assert quarterly_record(()) == ()
    result = quarterly_record(
        (
            WeeklyStatusFact(date(2026, 10, 4), "on_track"),
            WeeklyStatusFact(date(2026, 10, 11), "watch"),
            WeeklyStatusFact(date(2026, 10, 18), None),
            WeeklyStatusFact(date(2026, 10, 25), ""),
            WeeklyStatusFact(date(2026, 7, 5), None),
            WeeklyStatusFact(date(2025, 12, 28), "at_risk"),
        )
    )
    assert result == (
        {"quarter": "2026-Q4", "scored": 2, "on_track": 1, "percent": D("50")},
        {"quarter": "2026-Q3", "scored": 0, "on_track": 0, "percent": None},
        {"quarter": "2025-Q4", "scored": 1, "on_track": 0, "percent": D("0")},
    )


def test_leave_impact_before_after_masked_roster_and_no_input_mutation():
    day = date(2026, 10, 29)
    team = TeamFact("t", "", "UTC", min_staffing=2)
    engineer = EngineerFact("e", team, name="Fictional engineer")
    peers = (
        engineer,
        EngineerFact("peer", team, name="Fictional peer"),
        EngineerFact("away", team, name="Fictional away"),
        EngineerFact("inactive", team, name="Inactive", active=False),
        EngineerFact("left", team, name="Former", left_on=date(2026, 10, 1)),
    )
    rows = {("away", day): ScheduleFact(day, False, D(0), "sick_leave")}
    result = leave_impact(engineer, day, date(2026, 10, 30), peers, rows)
    assert len(result) == 1
    assert result[0] == {
        "date": day,
        "before": 2,
        "after": 1,
        "minimum": 2,
        "below_minimum": True,
        "estimate": False,
        "away": ("Fictional away",),
    }
    assert len(rows) == 1
    assert leave_impact(engineer, day, day, (engineer,), {})[0]["estimate"]
    assert leave_impact(engineer, date(2026, 10, 30), date(2026, 10, 30), peers, {}) == ()
