from datetime import date

import pytest

from teamscorecard.rules.calendar import analytics_period


def test_analytics_period_is_sunday_saturday_with_bounded_current_and_multiweek_ranges():
    today = date(2026, 10, 29)
    assert analytics_period(today) == (date(2026, 10, 18), date(2026, 10, 24))
    assert analytics_period(today, date(2026, 10, 20)) == (date(2026, 10, 18), date(2026, 10, 24))
    assert analytics_period(today, today) == (date(2026, 10, 25), today)
    assert analytics_period(today, weeks=8) == (date(2026, 8, 30), date(2026, 10, 24))
    for weeks in (0, 9):
        with pytest.raises(ValueError, match="between one and eight"):
            analytics_period(today, weeks=weeks)
    with pytest.raises(ValueError, match="Future"):
        analytics_period(today, date(2026, 10, 30))
