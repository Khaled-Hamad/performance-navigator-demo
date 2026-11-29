from datetime import date

import pytest
import time_machine
from django.core.cache import caches
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from teamscorecard.analytics.reporting import report
from teamscorecard.core.models import AppSetting, DataRevision
from teamscorecard.scorecards.models import QualityScore
from tests.http import response_body

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_data_quality_matrix_actual_messages_final_days_outstanding_and_scoped_exports(actors, signed_client):
    from teamscorecard.daylog.models import DailyLog
    from teamscorecard.notify.models import ReminderLog
    from teamscorecard.org.models import KpiTarget

    person, peer = actors["employee"], actors["peer_profile"]
    final_day = date(2026, 10, 22)
    KpiTarget.objects.create(
        name="Compliance target",
        kpi="compliance",
        scope="team",
        team=actors["team"],
        target=100,
        amber=90,
        red=80,
        direction="higher_is_better",
    )
    DailyLog.objects.create(
        engineer=person,
        log_date=final_day,
        status="submitted",
        total_hours=13,
        productive_hours=0,
    )
    DailyLog.objects.create(
        engineer=peer,
        log_date=date(2026, 10, 21),
        status="draft",
        total_hours=8,
        productive_hours=6,
    )
    DailyLog.objects.create(
        engineer=actors["manager_profile"],
        log_date=date(2026, 10, 20),
        status="returned",
        total_hours=6,
        productive_hours=6,
    )
    DailyLog.objects.create(
        engineer=actors["outsider"],
        log_date=final_day,
        status="approved",
        total_hours=13,
        productive_hours=0,
    )
    for who, day, kind, channel, result in (
        (person, final_day, "daily", "email", "sent"),
        (person, final_day, "daily", "push", "sent"),
        (person, final_day, "catch_up", "email", "sent"),
        (peer, date(2026, 10, 21), "daily", "email", "sent"),
        (person, final_day, "weekly", "email", "sent"),
        (person, date(2026, 10, 20), "daily", "email", "failed"),
        (actors["outsider"], final_day, "daily", "email", "sent"),
    ):
        ReminderLog.objects.create(engineer=who, date=day, reminder_type=kind, channel=channel, result=result)
    client = signed_client(actors["manager"])
    response = client.get("/analytics/data-quality?weeks=1", secure=True)
    assert response.status_code == 200
    values = {row["key"]: row["value"] for row in response.context["quality_summary"]}
    assert len(values) == 8 and values["reminders_sent"] == 5 and values["reminded_completed"] == 50
    assert values["compliance"] == response.context["aggregate"]["compliance"]
    assert (
        values["drafts"]
        == values["returned"]
        == values["long_days"]
        == values["zero_productive"]
        == values["no_entries"]
        == 1
    )
    assert len(response.context["outstanding_logs"]) == 2
    assert len(response.context["anomalies"]) == 3
    assert any(
        row["productive_hours"] == 0 and "Zero productive" in row["reasons"]
        for row in response.context["anomalies"]
    )
    assert b'data-chart="reminder-completions"' in response_body(
        response
    ) and b'data-chart="cases"' not in response_body(response)
    assert actors["outsider"].full_name.encode() not in response_body(response)
    trend = response.context["reminder_trends"][-1]
    assert trend["messages_sent"] == 5 and trend["logs_completed"] == 1 and trend["completed_pct"] == 50
    cell = next(row for row in response.context["compliance_matrix"] if row["engineer_id"] == str(person.pk))[
        "cells"
    ][0]
    detail = client.get(
        f"/analytics/engineer/{person.pk}?calendar=analytics&date={cell['week']}&weeks=1",
        secure=True,
    )
    assert detail.context["score"]["detail"]["compliance"]["value"] == str(cell["value"])
    selected = client.get("/analytics/data-quality", {"engineer": person.pk, "weeks": 1}, secure=True)
    selected_values = {row["key"]: row["value"] for row in selected.context["quality_summary"]}
    assert selected_values["reminders_sent"] == 4 and selected_values["reminded_completed"] == 100
    for table in ("quality-summary", "compliance-matrix", "reminder-trends", "outstanding", "anomalies"):
        export = client.get(
            "/analytics/data-quality", {"format": "csv", "table": table, "weeks": 1}, secure=True
        )
        assert export.status_code == 200 and actors["outsider"].full_name.encode() not in response_body(
            export
        )
        assert (
            client.get("/analytics/overview", {"format": "csv", "table": table}, secure=True).status_code
            == 400
        )
    historical = client.get("/analytics/data-quality", {"date": "2026-10-11", "weeks": 1}, secure=True)
    assert {row["key"]: row["value"] for row in historical.context["quality_summary"]}["reminders_sent"] == 0
    assert historical.context["reminder_trends"] == response.context["reminder_trends"]


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_cases_distinct_workloads_final_entries_scope_cache_and_exports(actors, signed_client):
    from decimal import Decimal

    from teamscorecard.daylog.models import DailyLog, TimeEntry
    from teamscorecard.org.models import WorkCategory, Workload
    from teamscorecard.rules.repository import Repository

    person = actors["employee"]
    primary = Workload.objects.create(name="Primary escalation queue")
    explicit = Workload.objects.create(name="Explicit escalation queue")
    person.primary_queue = primary
    person.save()
    category = WorkCategory.objects.create(
        name="Flagged escalation",
        group="case_work",
        is_productive=True,
        counts_as_escalation=True,
    )
    for who, status, day in (
        (person, "submitted", date(2026, 10, 22)),
        (person, "draft", date(2026, 10, 21)),
        (person, "returned", date(2026, 10, 20)),
        (actors["outsider"], "approved", date(2026, 10, 22)),
    ):
        log = DailyLog.objects.create(
            engineer=who,
            log_date=day,
            status=status,
            new_cases=1,
            cases_resolved=2,
            fcr_cases=1,
            escalations=1,
            backlog=3,
        )
        for workload, number, hours in (
            (None, "123456789", 1),
            (None, "123456789", 2),
            (None, "", Decimal("0.5")),
            (explicit, "123456789", 1),
        ):
            TimeEntry.objects.create(
                daily_log=log,
                engineer=who,
                entry_date=day,
                category=category,
                workload=workload,
                case_number=number,
                hours=hours,
            )
        TimeEntry.objects.create(
            daily_log=log,
            engineer=who,
            entry_date=day,
            category=actors["category"],
            case_number="123456789",
            hours=1,
        )
    day = date(2026, 10, 22)
    fallback_log = DailyLog.objects.create(
        engineer=actors["peer_profile"],
        log_date=day,
        status="approved",
    )
    TimeEntry.objects.create(
        daily_log=fallback_log,
        engineer=fallback_log.engineer,
        entry_date=day,
        category=category,
        hours=1,
    )
    repo = Repository([person], day, day)
    assert len(repo.escalation_facts(day, day)) == 4
    basic = report(actors["manager"], [person], date(2026, 10, 29), date(2026, 10, 18), 1)
    assert basic["escalation_workloads"] == ()
    full = report(
        actors["manager"],
        [person],
        date(2026, 10, 29),
        date(2026, 10, 18),
        1,
        include_cases=True,
    )
    grouped = {row["workload"]: row for row in full["escalation_workloads"]}
    assert grouped[primary.name] == {
        "workload": primary.name,
        "hours": Decimal("3.5"),
        "distinct_cases": 1,
        "unidentified_entries": 1,
    }
    assert grouped[explicit.name]["distinct_cases"] == 1 and grouped[explicit.name]["hours"] == 1
    assert {row["key"]: row for row in full["case_summary"]}["net_flow"]["status"] == "on_track"
    client = signed_client(actors["manager"])
    response = client.get("/analytics/cases", {"weeks": 1}, secure=True)
    assert response.status_code == 200 and len(response.context["case_summary"]) == 7
    assert len(response.context["escalation_workloads"]) == 3
    assert actors["outsider"].full_name.encode() not in response_body(response)
    for chart in ("net-flow", "fcr-weeks", "aht-weeks", "engineer-backlog", "escalation-workloads"):
        assert f'data-chart="{chart}"'.encode() in response_body(response)
    for table in ("case-summary", "escalations", "backlog", "trends"):
        export = client.get("/analytics/cases", {"weeks": 1, "format": "csv", "table": table}, secure=True)
        assert export.status_code == 200 and export["Content-Type"] == "text/csv; charset=utf-8"
        assert actors["outsider"].full_name.encode() not in response_body(export)
        assert client.get(
            "/analytics/overview", {"format": "csv", "table": table}, secure=True
        ).status_code == (200 if table == "trends" else 400)
    selected = client.get("/analytics/cases", {"weeks": 1, "workload": primary.pk}, secure=True)
    assert len(selected.context["rows"]) == 1 and len(selected.context["escalation_workloads"]) == 2
    category.counts_as_escalation = False
    category.save()
    refreshed = client.get("/analytics/cases?weeks=1", secure=True)
    assert refreshed.context["escalation_workloads"] == ()


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_scoped_report_cache_hits_and_immediate_quality_invalidation(
    actors, monkeypatch, django_assert_num_queries
):
    user, person = actors["manager"], actors["employee"]
    today, anchor = date(2026, 10, 29), date(2026, 10, 25)
    first = report(user, [person], today, anchor, 1)
    assert first["scores"][str(person.pk)]["values"]["csat"] is None
    with django_assert_num_queries(2):
        assert report(user, [person], today, anchor, 1) == first
    original = report(actors["ops"], [actors["outsider"]], today, anchor, 1)
    assert str(person.pk) not in original["scores"]
    QualityScore.objects.create(engineer=person, month=date(2026, 10, 1), csat_pct=95)
    second = report(user, [person], today, anchor, 1)
    assert second["scores"][str(person.pk)]["values"]["csat"] == "95.0"
    token = DataRevision.objects.get(pk=1).token
    with pytest.raises(RuntimeError), transaction.atomic():
        QualityScore.objects.filter(engineer=person).get().delete()
        assert DataRevision.objects.get(pk=1).token != token
        raise RuntimeError("Rollback fixture")
    assert DataRevision.objects.get(pk=1).token == token
    assert report(user, [person], today, anchor, 1) == second
    AppSetting.objects.create(key="worker_heartbeat", value="fixture")
    assert DataRevision.objects.get(pk=1).token == token
    caches["default"].set("authentication-fixture", "must survive", timeout=60)
    caches["analytics"].clear()
    assert caches["default"].get("authentication-fixture") == "must survive"
    caches["default"].delete("authentication-fixture")


@time_machine.travel("2026-11-01 12:00:00+00:00", tick=False)
def test_current_month_quality_does_not_replace_last_closed_week_quality(actors, signed_client):
    person = actors["employee"]
    QualityScore.objects.create(engineer=person, month=date(2026, 10, 1), csat_pct=88)
    current = QualityScore.objects.create(engineer=person, month=date(2026, 11, 1), csat_pct=95)
    client = signed_client(actors["engineer"])
    closed = client.get("/my/scorecard", secure=True)
    assert closed.status_code == 200 and closed.context["start"] == date(2026, 10, 25)
    assert closed.context["score"]["values"]["csat"] == "88.0"
    selected = client.get("/my/scorecard", {"mode": "month", "date": current.month}, secure=True)
    assert selected.status_code == 200 and selected.context["start"] == current.month
    assert selected.context["score"]["values"]["csat"] == "95.0"
    current.csat_pct = 96
    current.save(update_fields=["csat_pct"])
    refreshed = client.get("/my/scorecard", {"mode": "month", "date": current.month}, secure=True)
    assert refreshed.context["score"]["values"]["csat"] == "96.0"


def test_analytics_filter_scope_bad_periods_and_empty_scope(actors, signed_client):
    client = signed_client(actors["manager"])
    for params in (
        {"team": actors["other_team"].pk},
        {"engineer": actors["outsider"].pk},
        {"weeks": 9},
        {"date": "invalid"},
        {"date": "2050-01-01"},
    ):
        assert client.get("/analytics/overview", params, secure=True).status_code == 400
    response = client.get("/analytics/overview", {"format": "csv", "weeks": 2}, secure=True)
    assert response.status_code == 200 and actors["outsider"].full_name.encode() not in response_body(
        response
    )
    assert client.get("/analytics/overview", {"workload": "invalid"}, secure=True).status_code == 400
    assert client.get("/analytics/unknown", secure=True).status_code == 404
    assert signed_client(actors["engineer"]).get("/analytics/overview", secure=True).status_code == 403
    result = report(actors["ops"], [], date(2026, 10, 29), None, 1)
    assert result["scores"] == {} and result["aggregate"]["utilization"] is None


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_overview_actual_chart_tables_previous_period_exports_and_scope(actors, signed_client, monkeypatch):
    from teamscorecard.analytics import reporting
    from teamscorecard.daylog.models import DailyLog, TimeEntry
    from teamscorecard.org.models import KpiTarget
    from teamscorecard.rules import repository
    from teamscorecard.rules.repository import Repository

    category = actors["category"]
    category.colour = "#FFAA00"
    category.save()
    KpiTarget.objects.create(
        name="Chart team utilization",
        kpi="utilization",
        scope="team",
        team=actors["team"],
        target=75,
        amber=70,
        red=60,
        direction="higher_is_better",
    )
    for day, hours in ((date(2026, 10, 15), 1), (date(2026, 10, 22), 2)):
        log = DailyLog.objects.create(
            engineer=actors["employee"], log_date=day, status="submitted", cases_resolved=hours
        )
        TimeEntry.objects.create(
            daily_log=log,
            engineer=log.engineer,
            entry_date=day,
            category=category,
            hours=hours,
            case_number="2610290040005678",
        )
    client = signed_client(actors["manager"])
    periods = []
    loaded_through = []
    initialize = Repository.__init__
    score = Repository.score
    evaluate = repository.evaluate

    def track_load(repo, people, start, end, **options):
        loaded_through.append(end)
        initialize(repo, people, start, end, **options)

    def track_score(repo, engineer, start, end, **options):
        periods.append((engineer, start, end))
        return score(repo, engineer, start, end, **options)

    def track_evaluation(person, facts, targets, quality, start, end, *args, **options):
        assert all(start <= day.date <= end for day in facts)
        return evaluate(person, facts, targets, quality, start, end, *args, **options)

    def unexpected_time_matrix(*args, **options):
        pytest.fail("Overview HTML must not construct the time-analysis matrices.")

    with monkeypatch.context() as patch:
        patch.setattr(Repository, "__init__", track_load)
        patch.setattr(Repository, "score", track_score)
        patch.setattr(repository, "evaluate", track_evaluation)
        patch.setattr(reporting, "time_analysis", unexpected_time_matrix)
        response = client.get("/analytics/overview", {"team": actors["team"].pk}, secure=True)
    assert periods and len(periods) == len(set(periods))
    assert response.status_code == 200
    assert loaded_through == [response.context["end"]]
    assert len(response.context["overview_cards"]) == 5 and len(response.context["category_trends"]) == 6
    assert response.context["previous_start"] == date(2026, 10, 11)
    assert response.context["category_trends"][-1]["category_hours"][category.name] == 2
    assert response.context["category_colours"][category.name] == "#FFAA00"
    cards = {row["key"]: row for row in response.context["overview_cards"]}
    assert (
        cards["cases_resolved"]["value"] == 2
        and cards["cases_resolved"]["previous"] == 1
        and cards["cases_resolved"]["change"] == 1
    )
    assert b'data-chart="engineer-utilization"' in response_body(
        response
    ) and b'data-chart="category-weeks"' in response_body(response)
    assert b'data-chart="backlog"' in response_body(response)
    assert actors["outsider"].full_name.encode() not in response_body(response)
    for table in ("summary", "utilization", "category-trends", "trends", "engineer"):
        exported = client.get(
            "/analytics/overview", {"table": table, "format": "csv", "team": actors["team"].pk}, secure=True
        )
        assert exported.status_code == 200 and actors["outsider"].full_name.encode() not in response_body(
            exported
        )
    assert client.get("/analytics/overview?format=csv&table=invalid", secure=True).status_code == 400
    assert client.get("/analytics/overview?mode=month", secure=True).status_code == 400
    time = client.get("/analytics/time", {"weeks": 1}, secure=True)
    assert len(time.context["time_summary"]) == 6
    assert next(row for row in time.context["time_summary"] if row["key"] == "utilization")["target"] == 75
    own = next(row for row in time.context["time_matrix"] if row["engineer_id"] == str(actors["employee"].pk))
    assert own["cells"][0]["hours"] == 2 and own["cells"][0]["share"] == 100
    assert b'data-chart="pareto"' in response_body(time) and b'data-chart="nonproductive"' in response_body(
        time
    )
    for table in ("time-matrix", "pareto", "nonproductive"):
        exported = client.get("/analytics/time", {"weeks": 1, "format": "csv", "table": table}, secure=True)
        assert exported.status_code == 200 and actors["outsider"].full_name.encode() not in response_body(
            exported
        )
        existing_alias = client.get("/analytics/overview", {"format": "csv", "table": table}, secure=True)
        assert existing_alias.status_code == 200
        assert response_body(existing_alias) == response_body(exported)


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_mixed_team_drillthrough_keeps_each_displayed_engineer_week(actors, signed_client):
    client = signed_client(actors["leadership"])
    with CaptureQueriesContext(connection) as queries:
        response = client.get("/analytics/overview", secure=True)
    engineer_reads = [
        row["sql"].partition(" FROM ")[0]
        for row in queries
        if row["sql"].startswith("SELECT") and row["sql"].partition(" FROM ")[2].startswith('"org_engineer"')
    ]
    assert len(engineer_reads) == 2  # Profile existence and scoped report rows; no separate options read.
    assert all(
        '"org_engineer"."email"' not in sql and '"accounts_user"."password"' not in sql
        for sql in engineer_reads
    )
    rows = {row["engineer"].pk: row for row in response.context["rows"]}
    assert rows[actors["employee"].pk]["period_start"] == date(2026, 10, 18)
    assert rows[actors["outsider"].pk]["period_start"] == date(2026, 10, 18)
    for person in (actors["employee"], actors["outsider"]):
        row = rows[person.pk]
        target = f"/analytics/engineer/{person.pk}?date={row['period_start']}&calendar=analytics&weeks=1"
        assert target.replace("&", "&amp;").encode() in response_body(response)
        detail = client.get(target, secure=True)
        assert detail.context["start"] == row["period_start"]
        assert detail.context["score"] == row["score"]
    filtered = client.get(
        "/analytics/overview", {"team": actors["team"].pk, "include_left": "1"}, secure=True
    )
    assert f"/analytics/cases?team={actors['team'].pk}&amp;include_left=1".encode() in response_body(filtered)
    assert b'value="1" checked' in response_body(filtered)
    selected = client.get("/analytics/overview", {"engineer": actors["employee"].pk}, secure=True)
    assert [row["engineer"].pk for row in selected.context["rows"]] == [actors["employee"].pk]
    body = response_body(selected)
    assert f'<option value="{actors["employee"].pk}" selected>'.encode() in body
    assert f'<option value="{actors["outsider"].pk}">'.encode() in body
    assert b"0.0%" in response_body(filtered)


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_sunday_overtime_is_not_moved_or_lost_and_multiweek_drillthrough_is_exact(actors, signed_client):
    from decimal import Decimal

    from teamscorecard.daylog.models import DailyLog, TimeEntry
    from teamscorecard.rules.repository import Repository

    person = actors["outsider"]
    for day, hours, count in ((date(2026, 10, 18), 2, 1), (date(2026, 10, 25), 3, 2)):
        log = DailyLog.objects.create(engineer=person, log_date=day, status="submitted", cases_resolved=count)
        TimeEntry.objects.create(
            engineer=person,
            daily_log=log,
            entry_date=day,
            category=actors["category"],
            hours=hours,
            case_number="123456789",
        )
    client = signed_client(actors["leadership"])
    response = client.get("/analytics/overview", secure=True)
    row = next(item for item in response.context["rows"] if item["engineer"].pk == person.pk)
    assert Decimal(row["score"]["values"]["cases_resolved"]) == 1
    assert Decimal(row["score"]["totals"]["logged_hours"]) == 2
    native = Repository([person], date(2026, 10, 19), date(2026, 10, 25)).score(person.pk).payload()
    assert Decimal(native["values"]["cases_resolved"]) == 2
    for weeks in (1, 2, 8):
        response = client.get("/analytics/cases", {"weeks": weeks}, secure=True)
        row = next(item for item in response.context["rows"] if item["engineer"].pk == person.pk)
        detail = client.get(
            f"/analytics/engineer/{person.pk}",
            {"calendar": "analytics", "date": response.context["period_anchor"], "weeks": weeks},
            secure=True,
        )
        assert detail.status_code == 200 and detail.context["score"] == row["score"]
        assert detail.context["start"] == row["period_start"]
        assert detail.context["snapshot"] is None
        assert b"Acknowledge" not in response_body(detail)
        assert f"/my/log?date={row['period_start']}".encode() not in response_body(detail)
    for params in ({"calendar": "unknown"}, {"calendar": "analytics", "weeks": 9}):
        assert client.get(f"/analytics/engineer/{person.pk}", params, secure=True).status_code == 400
