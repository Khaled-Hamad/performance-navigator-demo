from datetime import date

import pytest
from django.db import connection

from teamscorecard.daylog.models import DailyLog, TimeEntry

pytestmark = pytest.mark.django_db


def test_postgresql_entry_numbers_keep_all_digits_after_six_digit_boundary(actors):
    person = actors["employee"]
    day = date(2026, 10, 29)
    log = DailyLog.objects.create(engineer=person, log_date=day)
    with connection.cursor() as cursor:
        cursor.execute("SELECT last_value FROM daylog_entry_number")
        base = max(cursor.fetchone()[0], 999998)
        cursor.execute("SELECT setval('daylog_entry_number', %s, true)", [base])
    numbers = []
    for offset in range(1, 4):
        row = TimeEntry.objects.create(
            daily_log=log,
            engineer=person,
            entry_date=day,
            category=actors["category"],
            hours=1,
            case_number="2610290040005678",
        )
        row.refresh_from_db()
        assert row.entry_no == f"TE-{base + offset:06d}"
        numbers.append(row.entry_no)
    assert len(set(numbers)) == 3 and len(numbers[-1]) > 9
