import asyncio
import csv
import io
import warnings

import pytest

from teamscorecard.accounts.models import SecurityEvent
from teamscorecard.core.exports import csv_response
from tests.http import response_body

pytestmark = pytest.mark.django_db(transaction=True)


def test_csv_is_lazy_complete_formula_safe_and_audited(actors):
    read = []

    def rows():
        for index in range(5001):
            read.append(index)
            yield [index, "=1+1", None, 'comma,quote"']

    response = csv_response(actors["ops"], "fixture", ["Row", "Value", "Blank", "Quoted"], rows())
    assert response.streaming and read == []
    iterator = iter(response.streaming_content)
    assert next(iterator) == b"Row,Value,Blank,Quoted\r\n" and read == []
    assert next(iterator) == b'0,\'=1+1,,"comma,quote"""\r\n'
    assert read == [0]
    body = b"".join(iterator)
    parsed = list(csv.reader(io.StringIO(body.decode())))
    assert len(parsed) == 5000 and parsed[-1][0] == "5000"
    assert all(row[1] == "'=1+1" for row in parsed)
    assert (
        SecurityEvent.objects.filter(user=actors["ops"], event="export", detail__resource="fixture").count()
        == 1
    )


def test_async_csv_consumption_is_bounded_and_warning_free(actors):
    read = []

    def rows():
        for index in range(1000):
            read.append(index)
            yield [index, "@" + "x" * 2000]

    response = csv_response(actors["ops"], "fixture", ["Row", "Text"], rows())

    async def first_chunk():
        iterator = response.__aiter__()
        assert await anext(iterator) == b"Row,Text\r\n"
        assert 0 < len(read) < 128
        await iterator.aclose()

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        asyncio.run(first_chunk())
    response.close()


def test_native_leave_export_never_fills_an_unbounded_queryset_cache(actors, signed_client, monkeypatch):
    from django.db.models import QuerySet
    from django.utils import timezone

    from teamscorecard.schedule.models import LeaveRequest

    today = timezone.now().date()
    LeaveRequest.objects.create(
        engineer=actors["employee"], start_date=today, end_date=today, leave_type="sick"
    )
    original = QuerySet.__iter__

    def guard(queryset):
        assert queryset.model is not LeaveRequest, "Export must use the bounded ORM iterator."
        return original(queryset)

    monkeypatch.setattr(QuerySet, "__iter__", guard)
    response = signed_client(actors["manager"]).get("/console/leave?view=year&format=csv", secure=True)
    assert response.status_code == 200 and response.streaming
    rows = list(csv.reader(io.StringIO(response_body(response).decode())))
    assert len(rows) == 2 and rows[1][0] == actors["employee"].full_name
