import cProfile
import io
import json
import math
import platform
import pstats
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import perf_counter

import pytest
import time_machine
from django.core.cache import caches
from django.db import connection

from teamscorecard.core.models import DataRevision
from teamscorecard.daylog.models import DailyLog, TimeEntry
from teamscorecard.daylog.services import COUNTERS
from teamscorecard.jobs.models import JobRun, JobSetting
from teamscorecard.jobs.tasks import run_job, tick_at
from teamscorecard.org.models import Engineer, KpiTarget, WorkCategory
from teamscorecard.rules.calendar import dates, is_team_working_day, month_shift
from teamscorecard.rules.repository import Repository
from teamscorecard.scorecards.models import QualityScore, WeeklyScorecard
from teamscorecard.setup.seed import JOB_TIMES
from tests.http import response_body

pytestmark = [pytest.mark.load, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def year_population(actors):
    today = date(2026, 10, 29)
    teams = (actors["team"], actors["other_team"])
    role = actors["employee"].job_role
    Engineer.objects.bulk_create(
        [
            Engineer(
                full_name=f"Load fixture {number:03}",
                email=f"load-fixture-{number}@example.com",
                team=teams[number % 2],
                job_role=role,
                start_date=date(2025, 1, 1),
            )
            for number in range(196)
        ],
        batch_size=100,
    )
    people = list(Engineer.objects.select_related("team", "job_role"))
    assert len(people) == 200
    case = actors["category"]
    training = WorkCategory.objects.create(name="Load training", group="enablement", counts_as_training=True)
    for team in teams:
        for key, target, amber, red in (
            ("utilization", 75, 70, 60),
            ("compliance", 100, 95, 85),
            ("cases_resolved", 8, 6, 4),
            ("training_hours", 8, 6, 4),
        ):
            KpiTarget.objects.create(
                name=f"Load {team.pk} {key}",
                kpi=key,
                scope="team",
                team=team,
                direction="higher_is_better",
                target=target,
                amber=amber,
                red=red,
            )
    team_facts = {team.pk: Repository.team_fact(team) for team in teams}
    start = today - timedelta(days=365)
    logs = [
        DailyLog(
            engineer=person,
            log_date=day,
            status="returned" if index % 20 == 0 else "submitted",
            planned_hours=8,
            total_hours=8,
            productive_hours=6,
            utilization_pct=75,
            new_cases=3,
            cases_worked=4,
            cases_resolved=2,
            fcr_cases=1,
            backlog=10,
            escalations=1,
            collaborations=1,
        )
        for person in people
        for index, day in enumerate(dates(start, today - timedelta(days=1)))
        if is_team_working_day(team_facts[person.team_id], day)
    ]
    DailyLog.objects.bulk_create(logs, batch_size=500)
    for offset in range(0, len(logs), 500):
        TimeEntry.objects.bulk_create(
            [
                TimeEntry(
                    daily_log=log,
                    engineer_id=log.engineer_id,
                    entry_date=log.log_date,
                    category=category,
                    hours=hours,
                    case_number="2610290040005678" if category.requires_case else "",
                )
                for log in logs[offset : offset + 500]
                for category, hours in ((case, Decimal(6)), (training, Decimal(2)))
            ],
            batch_size=500,
        )
    QualityScore.objects.bulk_create(
        [
            QualityScore(
                engineer=person,
                month=month_shift(today, -offset),
                csat_pct=95,
                csat_responses=20,
                quality_audit_pct=93,
                audits=5,
            )
            for person in people
            for offset in range(12)
        ],
        batch_size=500,
    )
    for code, at in JOB_TIMES.items():
        JobSetting.objects.create(job_code=code, enabled=True, params={"time": at})
    DataRevision.objects.update_or_create(pk=1, defaults={"token": uuid.uuid4()})
    with connection.cursor() as cursor:
        for model in (DailyLog, TimeEntry, Engineer, QualityScore):
            cursor.execute(f'ANALYZE "{model._meta.db_table}"')
    return {
        "today": today,
        "start": start,
        "teams": teams,
        "logs": len(logs),
        "entries": len(logs) * 2,
    }


def samples(count, operation):
    values = []
    for _ in range(count):
        started = perf_counter()
        operation()
        values.append((perf_counter() - started) * 1000)
    return values


def percentile95(values):
    return sorted(values)[math.ceil(len(values) * 0.95) - 1]


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_spec_17_8_full_population_budgets(year_population, actors, signed_client):
    population = year_population
    assert population["logs"] >= 50000
    assert DailyLog.objects.count() == population["logs"]
    assert TimeEntry.objects.count() == population["entries"]
    engineer_client = signed_client(actors["engineer"])
    leader_client = signed_client(actors["leadership"])
    assert engineer_client.get("/healthz", secure=True).status_code == 204

    def my_day():
        response = engineer_client.get("/my", secure=True)
        assert response.status_code == 200
        assert response.context["engineer"].pk == actors["employee"].pk

    def submit():
        log = DailyLog.objects.filter(engineer=actors["employee"], log_date=population["today"]).first()
        categories = list(
            log.entries.values_list("category_id", flat=True)
            if log
            else WorkCategory.objects.filter(is_active=True).values_list("pk", flat=True)
        )
        entries = {
            f"entries-{index}-{key}": value
            for index, category in enumerate(categories)
            for key, value in {
                "category": category,
                "hours": "8" if category == actors["category"].pk else "0",
                "case_number": "2610290040005678" if category == actors["category"].pk else "",
            }.items()
        }
        response = engineer_client.post(
            "/my/log",
            {
                "date": population["today"],
                "version": log.version if log else 0,
                "intent": "submit",
                **dict.fromkeys(COUNTERS, 0),
                "entries-TOTAL_FORMS": len(categories),
                "entries-INITIAL_FORMS": len(categories),
                "entries-MIN_NUM_FORMS": 0,
                "entries-MAX_NUM_FORMS": 100,
                **entries,
            },
            secure=True,
        )
        assert response.status_code == 302, (
            response.status_code,
            response.context["form"].errors if response.context else response_body(response)[:500],
        )
        assert (
            DailyLog.objects.get(engineer=actors["employee"], log_date=population["today"]).status
            == "submitted"
        )

    def overview():
        response = leader_client.get("/analytics/overview", secure=True)
        assert response.status_code == 200 and len(response.context["rows"]) == 200
        assert response.context["aggregate"]["cases_resolved"] > 0

    day_ms = samples(10, my_day)
    submit_ms = samples(10, submit)
    caches["analytics"].clear()
    profile = cProfile.Profile()
    profile.runcall(overview)
    profile_text = io.StringIO()
    pstats.Stats(profile, stream=profile_text).strip_dirs().sort_stats("cumulative").print_stats(60)
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/performance-profile.txt").write_text(profile_text.getvalue(), encoding="utf-8")
    cold_ms = []
    for _ in range(20):
        caches["analytics"].clear()
        cold_ms.extend(samples(1, overview))
    warm_ms = samples(20, overview)
    started = perf_counter()
    for team in population["teams"]:
        run = JobRun.objects.create(
            job_code="F5", team=team, run_date=population["today"], slot="load-performance"
        )
        result = run_job(run.pk)
        assert result["snapshots"] == Engineer.objects.filter(team=team).count()
    f5_ms = (perf_counter() - started) * 1000
    assert WeeklyScorecard.objects.count() == 200
    tick_ms = samples(10, lambda: tick_at(datetime(2026, 10, 29, 8, tzinfo=UTC)))
    assert JobRun.objects.filter(job_code="F1", status="queued").count() == 2
    evidence = {
        "status": "measured",
        "scope": "Development host, real PostgreSQL, actual rendered Django requests and persisted jobs; not Linux/container acceptance.",
        "host": platform.system(),
        "engineers": 200,
        "days": 365,
        "daily_logs": population["logs"],
        "time_entries": population["entries"],
        "my_day_ms": day_ms,
        "submit_ms": submit_ms,
        "p1_uncached_ms": cold_ms,
        "p1_cached_ms": warm_ms,
        "p1_uncached_p95_ms": percentile95(cold_ms),
        "p1_cached_p95_ms": percentile95(warm_ms),
        "f5_all_engineers_ms": f5_ms,
        "tick_ms": tick_ms,
    }
    passed = (
        max(day_ms) < 500
        and max(submit_ms) < 800
        and percentile95(cold_ms) < 1500
        and percentile95(warm_ms) < 1500
        and f5_ms < 60000
        and max(tick_ms) < 2000
    )
    evidence["status"] = "passed" if passed else "failed"
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/performance.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    assert passed, json.dumps(evidence, indent=2)
