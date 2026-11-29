from datetime import date
from decimal import Decimal

from teamscorecard.rules.engine import entry_totals, evaluate
from teamscorecard.rules.facts import CategoryFact, DayFact, EngineerFact, EntryFact, TargetFact, TeamFact


def test_frozen_entry_totals_preserve_overlapping_flags_and_category_groups():
    cases = CategoryFact("Case work", "case_work", True, False, False)
    practice = CategoryFact("Practice", "enablement", True, True, True)
    admin = CategoryFact("Admin", "shrinkage", False, False, False)
    result = entry_totals(
        (
            EntryFact(Decimal("1.25"), cases),
            EntryFact(Decimal("2.50"), cases),
            EntryFact(Decimal("0.75"), practice),
            EntryFact(Decimal("1.00"), admin),
        )
    )
    assert result == {
        "hours_total": Decimal("5.50"),
        "hours_productive": Decimal("4.50"),
        "hours_case_work": Decimal("3.75"),
        "hours_training": Decimal("0.75"),
        "hours_mentorship": Decimal("0.75"),
        "hours_by_category": {"Case work": Decimal("3.75"), "Practice": Decimal("0.75"), "Admin": Decimal(1)},
    }
    empty = entry_totals(())
    assert empty["hours_total"] == 0 and empty["hours_by_category"] == {}
    result["hours_by_category"].clear()
    assert entry_totals((EntryFact(Decimal(1), cases),))["hours_by_category"] == {"Case work": 1}


def test_aggregate_trends_skip_presentation_detail_without_changing_any_metric():
    day = date(2026, 10, 29)
    person = EngineerFact("e", TeamFact("t", "Cairo", "Africa/Cairo"))
    facts = (DayFact("e", day, True, Decimal(8), "submitted", True, True, hours_productive=Decimal(6)),)
    targets = (TargetFact("utilization", "team", "t", Decimal(75), Decimal(70), Decimal(60)),)
    full = evaluate(person, facts, targets, (), day, day)
    trend = evaluate(person, facts, targets, (), day, day, include_detail=False)
    assert full.values == trend.values and full.totals == trend.totals
    assert full.hours_by_category == trend.hours_by_category
    assert full.overall_status == "on_track" and full.detail
    assert not trend.detail and trend.overall_status is None
