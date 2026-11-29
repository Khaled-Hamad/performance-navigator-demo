import hashlib
import json

from django.core.cache import caches
from django.utils import timezone

from teamscorecard.core.models import DataRevision
from teamscorecard.rules import ENGINE_VERSION
from teamscorecard.rules.analytics import (
    case_summary,
    category_hours,
    compliance_analysis,
    escalation_workloads,
    overview_cards,
    pareto,
    quality,
    summary,
    time_analysis,
)
from teamscorecard.rules.calendar import analytics_windows
from teamscorecard.rules.engine import LEVEL
from teamscorecard.rules.repository import Repository


def report(
    user, people, today, anchor, weeks, *, include_cases=False, include_quality=False, include_time=True
):
    revision, _ = DataRevision.objects.get_or_create(pk=1)
    identity = [
        "v9",
        ENGINE_VERSION,
        str(user.pk),
        user.security_version,
        str(revision.token),
        today.isoformat(),
        anchor.isoformat() if anchor else "",
        weeks,
        include_cases,
        include_quality,
        include_time,
        sorted(str(e.pk) for e in people),
    ]
    key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    cache = caches["analytics"]
    result = cache.get(key)
    if result is not None:
        return result
    windows = analytics_windows(today, anchor, weeks)
    start, end = windows["start"], windows["end"]
    team_ranges = {str(person.pk): (start, end) for person in people}
    trend_weeks = windows["trend_weeks"]
    load_end = windows["load_end"] if include_quality else windows["score_load_end"]
    repo = Repository(people, windows["load_start"], load_end)
    scores = tuple(repo.score(e.pk, start, end) for e in people)
    previous = windows["previous_start"], windows["previous_end"]
    previous_scores = tuple(repo.score(e.pk, *previous, include_detail=False) for e in people)
    trends = []
    for week, week_end in trend_weeks:
        if (week, week_end) == (start, end):
            values = scores
        elif (week, week_end) == previous:
            values = previous_scores
        else:
            values = tuple(repo.score(e.pk, week, week_end, include_detail=False) for e in people)
        trends.append(
            {
                "week": week.isoformat(),
                "category_hours": category_hours(values),
                **{
                    name: str(value) if value is not None else None for name, value in summary(values).items()
                },
            }
        )
    detailed_quality = (
        compliance_analysis(
            tuple(repo.engineers.values()),
            scores,
            tuple(
                (first, last, tuple(repo.score(e.pk, first, last) for e in people))
                for first, last in windows["selected_weeks"]
            ),
            windows["trend_weeks"],
            repo.raw_log_facts(windows["load_start"], windows["load_end"]),
            repo.reminder_facts(windows["load_start"], windows["load_end"]),
            start,
            end,
        )
        if include_quality
        else {}
    )
    quality_data = (
        detailed_quality["quality"]
        if include_quality
        else quality(repo.raw_log_facts(start, end), repo.reminded_days(start, end))
    )
    names = {str(e.pk): e.full_name for e in people}
    category_totals = category_hours(scores)
    cards = overview_cards(tuple(repo.engineers.values()), scores, previous_scores, repo.targets, start, end)
    cards_by_key = {row["key"]: row for row in cards}
    if include_quality:
        detailed_quality["quality_summary"] = tuple(
            {**row, **cards_by_key.get(row["key"], {})} for row in detailed_quality["quality_summary"]
        )
    time_data = {}
    if include_time:
        time_data = time_analysis(tuple(repo.engineers.values()), scores)
        time_data["time_summary"] = tuple(
            {**row, **cards_by_key.get(row["key"], {})} for row in time_data["time_summary"]
        )
        time_data["pareto"] = pareto(category_totals, repo.productive_categories())
    case_cards = tuple({**row, **cards_by_key.get(row["key"], {})} for row in case_summary(scores))
    result = {
        **time_data,
        "scores": {str(e.pk): score.payload() for e, score in zip(people, scores, strict=True)},
        "level_columns": tuple(key for key in LEVEL if any(key in score.detail for score in scores)),
        "periods": team_ranges,
        "aggregate": summary(scores),
        "overview_cards": cards,
        "case_summary": case_cards,
        "escalation_workloads": escalation_workloads(repo.escalation_facts(start, end))
        if include_cases
        else (),
        "previous_start": windows["previous_start"],
        "previous_end": windows["previous_end"],
        "category_trends": trends[-6:],
        "category_colours": repo.category_colours,
        "trends": trends,
        "category_totals": category_totals,
        "quality": quality_data,
        "anomalies": [{**row, "engineer": names[row["engineer_id"]]} for row in quality_data["anomalies"]],
        "data_as_of": timezone.now(),
        "report_start": start,
        "report_end": end,
        "period_anchor": windows["anchor"],
        "weeks": weeks,
        **detailed_quality,
    }
    cache.set(key, result, timeout=300)
    return result
