from decimal import Decimal

import pytest
from django.template.loader import render_to_string

from teamscorecard.rules.display import bullet, label, metric


@pytest.mark.parametrize(
    "value,key,expected",
    [
        (None, "utilization", "\u2014"),
        ("", "aht", "\u2014"),
        (0, "utilization", "0.0%"),
        (Decimal("76.25"), "compliance", "76.3%"),
        (Decimal("2.50"), "training_hours", "2.5 h"),
        (Decimal("10.00"), "aht", "10 h"),
        (Decimal("0.00"), "hours", "0 h"),
        (Decimal("12.345"), "mentorship_hours", "12.35 h"),
        (0, "cases_resolved", "0"),
        (Decimal("12.6"), "open_backlog", "13"),
    ],
)
def test_typed_metric_format(value, key, expected):
    assert metric(value, key) == expected


def test_kpi_tiles_labels_units_and_true_blanks():
    html = render_to_string(
        "components/kpis.html",
        {
            "kpis": [
                ("utilization", {"value": 0, "target": 75, "status": "needs_support"}),
                ("cases_resolved", {"value": 2, "target": 20, "status": "on_track"}),
                ("open_backlog", {"value": None, "target": 15, "status": None}),
            ]
        },
    )
    assert "Cases resolved" in html and "Open backlog" in html and "Casesresolved" not in html
    assert ">0.0%</div>" in html and ">\u2014</div>" in html and "Needs support" in html
    assert label("quality_audit") == "Quality audit score"
    with pytest.raises(ValueError):
        metric("NaN", "utilization")
    assert bullet({"value": None}) is None
    assert bullet({"value": "70", "target": "75", "amber": "70", "red": "60"}) == {
        "value": Decimal(70),
        "max": Decimal("82.5"),
        "low": Decimal(60),
        "high": Decimal(70),
        "optimum": Decimal(75),
    }
