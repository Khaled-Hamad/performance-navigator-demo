import json
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import time_machine
from django.test import RequestFactory

from teamscorecard.analytics.views import engineer as analytics_engineer
from teamscorecard.assistant.tools import Tools
from teamscorecard.myday.views import scorecard_context
from teamscorecard.rules.repository import Repository
from teamscorecard.scorecards.services import snapshot

from .dataset import TODAY, build, cases

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_frozen_cross_surface_parity(monkeypatch):
    expected = json.loads((Path(__file__).parent / "2026-10-29.json").read_text(encoding="utf-8"))["cases"]
    people = build()
    seen = set()
    captured = {}

    def render(request, template, context):
        captured.update(context)
        from django.http import HttpResponse

        return HttpResponse()

    monkeypatch.setattr("teamscorecard.analytics.views.render", render)
    for engineer, start, end in cases(people):
        key = f"{engineer.full_name}|{start}"
        seen.add(key)
        score = Repository([engineer], start, end).score(engineer.pk).payload()
        assert score == expected[key], key
        assert scorecard_context(engineer, {"date": start.isoformat()})["score"] == expected[key], key
        row = snapshot([engineer], start)[0]
        row.refresh_from_db()
        assert row.kpi_detail == expected[key]["detail"], key
        assert row.overall_status == (expected[key]["overall_status"] or ""), key
        for name, value in expected[key]["totals"].items():
            actual = getattr(row, name)
            assert actual is None if value is None else actual == Decimal(str(value)), (key, name)
        request = RequestFactory().get("/analytics/engineer/" + str(engineer.pk), {"date": start.isoformat()})
        request.user = engineer.user
        analytics_engineer(request, engineer.pk)
        assert captured["score"] == expected[key], key
        if end == TODAY:
            assert Tools(engineer.user).my_week() == expected[key], key
    assert seen == set(expected)


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_seven_negative_controls_are_detected():
    from dataclasses import replace
    from datetime import date

    from teamscorecard.rules.calendar import week_start
    from teamscorecard.rules.engine import evaluate, overall
    from teamscorecard.rules.facts import QualityFact

    expected = json.loads((Path(__file__).parent / "2026-10-29.json").read_text(encoding="utf-8"))["cases"]
    people = build()
    custom = next(e for e in people if e.full_name == "Golden Custom")
    mariam = next(e for e in people if e.full_name == "Mariam Adel")
    omar = next(e for e in people if e.full_name == "Omar Farouk")
    mutations = []
    for label, engineer, start in [
        ("draft", custom, date(2026, 10, 25)),
        ("returned", mariam, date(2026, 10, 25)),
        ("holiday", omar, date(2026, 10, 4)),
        ("today", custom, date(2026, 10, 25)),
    ]:
        repo = Repository([engineer], start, min(start + timedelta(days=6), TODAY))
        facts = repo.day_facts(engineer.pk)
        changed = tuple(
            replace(f, is_final=True, hours_productive=Decimal(8), cases_resolved=3)
            if label in {"draft", "returned"} and f.log_status == label
            else replace(f, is_due=True)
            if label == "holiday" and f.date == date(2026, 10, 6) or label == "today" and f.date == TODAY
            else f
            for f in facts
        )
        result = evaluate(
            repo.engineers[str(engineer.pk)], changed, repo.targets, repo.quality, start, repo.end
        ).payload()
        mutations.append((label, result, expected[f"{engineer.full_name}|{start}"]))
    start = week_start(Repository.team_fact(custom.team), TODAY)
    repo = Repository([custom], start, TODAY)
    original = repo.score(custom.pk).payload()
    no_level = {
        **original,
        "overall_status": overall(
            v["status"]
            for k, v in original["detail"].items()
            if k not in {"mentorship_hours", "fcr", "aht", "csat", "quality_audit"}
        ),
    }
    mutations.append(("omitted level KPI", no_level, expected[f"{custom.full_name}|{start}"]))
    team_first = tuple(
        replace(t, scope="engineer", owner_id=str(custom.pk))
        if t.scope == "team" and t.owner_id == str(custom.team_id)
        else replace(t, scope="team", owner_id=str(custom.team_id))
        if t.scope == "engineer" and t.kpi == "cases_resolved"
        else t
        for t in repo.targets
    )
    mutations.append(
        (
            "target precedence",
            evaluate(
                repo.engineers[str(custom.pk)],
                repo.day_facts(custom.pk),
                team_first,
                repo.quality,
                start,
                TODAY,
            ).payload(),
            original,
        )
    )
    wrong_quality = (QualityFact(str(custom.pk), date(2026, 10, 1), Decimal(1), Decimal(1)),)
    mutations.append(
        (
            "another person's quality",
            evaluate(
                repo.engineers[str(custom.pk)],
                repo.day_facts(custom.pk),
                repo.targets,
                wrong_quality,
                start,
                TODAY,
            ).payload(),
            original,
        )
    )
    assert len(mutations) == 7
    for label, mutated, baseline in mutations:
        assert mutated != baseline, f"The golden suite failed to detect: {label}"
