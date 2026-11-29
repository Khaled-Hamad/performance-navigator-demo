from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from .engine import Score, aggregate, divide, overall, resolve_target, status
from .facts import EngineerFact, EscalationFact, ReminderFact, TargetFact


@dataclass(frozen=True)
class LogFact:
    engineer_id: str
    date: date
    status: str
    total_hours: Decimal
    productive_hours: Decimal
    is_working: bool
    entry_count: int


def summary(scores: tuple[Score, ...]) -> dict:
    result = aggregate(scores)
    result["nonproductive_hours"] = result["logged_hours"] - result["productive_hours"]
    result["nonproductive_share"] = divide(result["nonproductive_hours"], result["logged_hours"], 100)
    result["case_work_share"] = divide(result["case_work_hours"], result["logged_hours"], 100)
    result["net_flow"] = result["new_cases"] - result["cases_resolved"]
    result["net_flow_status"] = (
        "on_track" if result["net_flow"] < 0 else "watch" if result["net_flow"] > 0 else None
    )
    return result


def case_summary(scores: tuple[Score, ...]) -> tuple[dict, ...]:
    values = summary(scores)
    return tuple(
        {
            "key": key,
            "value": values[key],
            "status": values["net_flow_status"] if key == "net_flow" else None,
        }
        for key in (
            "new_cases",
            "cases_resolved",
            "net_flow",
            "open_backlog",
            "aht",
            "fcr",
            "escalation_rate",
        )
    )


def escalation_workloads(entries: tuple[EscalationFact, ...]) -> tuple[dict, ...]:
    hours: dict[str, Decimal] = defaultdict(Decimal)
    cases: dict[str, set[str]] = defaultdict(set)
    unidentified: dict[str, int] = defaultdict(int)
    for row in entries:
        hours[row.workload] += row.hours
        if row.case_number:
            cases[row.workload].add(row.case_number)
        else:
            unidentified[row.workload] += 1
    return tuple(
        {
            "workload": workload,
            "hours": hours[workload],
            "distinct_cases": len(cases[workload]),
            "unidentified_entries": unidentified[workload],
        }
        for workload in sorted(hours)
    )


def category_hours(scores: tuple[Score, ...]) -> dict[str, Decimal]:
    result: dict[str, Decimal] = defaultdict(Decimal)
    for score in scores:
        for category, hours in score.hours_by_category.items():
            result[category] += hours
    return dict(result)


def share_band(share: Decimal | None) -> int:
    if share is None or share == 0:
        return 0
    return 1 if share <= 25 else 2 if share <= 50 else 3 if share <= 75 else 4


def time_analysis(engineers: tuple[EngineerFact, ...], scores: tuple[Score, ...]) -> dict:
    categories = tuple(sorted(category_hours(scores)))
    matrix, nonproductive = [], []
    for engineer, score in zip(engineers, scores, strict=True):
        totals = summary((score,))
        cells = []
        for name in categories:
            hours = score.hours_by_category.get(name, Decimal(0))
            share = divide(hours, totals["logged_hours"], 100)
            cells.append({"name": name, "hours": hours, "share": share, "band": share_band(share)})
        matrix.append({"engineer_id": engineer.id, "name": engineer.name, "cells": cells})
        nonproductive.append(
            {
                "engineer_id": engineer.id,
                "name": engineer.name,
                "share": totals["nonproductive_share"],
                "hours": totals["nonproductive_hours"],
                "logged_hours": totals["logged_hours"],
                "training_hours": totals["training_hours"],
            }
        )
    aggregate_values = summary(scores)
    return {
        "time_categories": categories,
        "time_matrix": tuple(matrix),
        "nonproductive_by_engineer": tuple(nonproductive),
        "time_summary": tuple(
            {"key": key, "value": aggregate_values[key]}
            for key in (
                "logged_hours",
                "productive_hours",
                "utilization",
                "nonproductive_share",
                "training_hours",
                "case_work_share",
            )
        ),
    }


def overview_cards(
    engineers: tuple[EngineerFact, ...],
    scores: tuple[Score, ...],
    previous: tuple[Score, ...],
    targets: tuple[TargetFact, ...],
    start: date,
    end: date,
) -> tuple[dict, ...]:
    current_values, previous_values = summary(scores), summary(previous)
    by_team: dict[str, list[tuple[EngineerFact, Score]]] = defaultdict(list)
    for engineer, score in zip(engineers, scores, strict=True):
        by_team[engineer.team.id].append((engineer, score))
    result = []
    for key in ("utilization", "cases_resolved", "open_backlog", "compliance", "training_hours"):
        team_targets = []
        for team in sorted(by_team):
            rows = by_team[team]
            factor = sum((score.detail[key]["factor"] for _, score in rows), Decimal(0)) / len(rows)
            target = resolve_target(EngineerFact("", rows[0][0].team), key, targets, start, end, factor)
            if target is not None:
                team_targets.append(target)
        target = (
            replace(
                max(team_targets, key=lambda row: (row.effective_from or date.min, row.owner_id)),
                **{
                    field: sum(getattr(row, field) for row in team_targets) / len(team_targets)
                    for field in ("target", "amber", "red")
                },
            )
            if team_targets
            else None
        )
        value, prior = current_values[key], previous_values[key]
        result.append(
            {
                "key": key,
                "value": value,
                "previous": prior,
                "change": Decimal(value) - Decimal(prior)
                if value is not None and prior is not None
                else None,
                "target": target.target if target else None,
                "direction": target.direction if target else None,
                "status": (
                    overall(score.detail[key]["status"] for score in scores)
                    if key == "open_backlog"
                    else status(value, target, bool(current_values["days_scheduled"]))
                ),
            }
        )
    return tuple(result)


def quality(logs: tuple[LogFact, ...], reminders: frozenset[tuple[str, date]]) -> dict:
    final = {(log.engineer_id, log.date) for log in logs if log.status in {"submitted", "approved"}}
    anomalies = []
    counts = {"drafts": 0, "returned": 0, "long_days": 0, "zero_productive": 0, "no_entries": 0}
    for log in logs:
        reasons = []
        if log.status == "draft":
            counts["drafts"] += 1
            reasons.append("Outstanding draft")
        if log.status == "returned":
            counts["returned"] += 1
            reasons.append("Returned for correction")
        if log.total_hours > 12:
            counts["long_days"] += 1
            reasons.append("Over 12 hours")
        if (log.engineer_id, log.date) in final:
            if log.is_working and log.productive_hours == 0:
                counts["zero_productive"] += 1
                reasons.append("Zero productive hours")
            if log.entry_count == 0:
                counts["no_entries"] += 1
                reasons.append("No time entries")
        if reasons:
            anomalies.append(
                {
                    "engineer_id": log.engineer_id,
                    "date": log.date,
                    "reasons": ", ".join(reasons),
                    "hours": log.total_hours,
                    "productive_hours": log.productive_hours,
                }
            )
    return {
        **counts,
        "anomalies": anomalies,
        "reminded_days": len(reminders),
        "reminded_completed_pct": divide(len(final & reminders), len(reminders), 100),
    }


def reminded_days(reminders: tuple[ReminderFact, ...]) -> frozenset[tuple[str, date]]:
    return frozenset(
        (row.engineer_id, row.date)
        for row in reminders
        if row.result == "sent" and row.reminder_type in {"daily", "catch_up"}
    )


def compliance_analysis(
    engineers: tuple[EngineerFact, ...],
    scores: tuple[Score, ...],
    weekly_scores: tuple[tuple[date, date, tuple[Score, ...]], ...],
    trend_periods: tuple[tuple[date, date], ...],
    logs: tuple[LogFact, ...],
    reminders: tuple[ReminderFact, ...],
    start: date,
    end: date,
) -> dict:
    selected_logs = tuple(row for row in logs if start <= row.date <= end)
    selected_reminders = tuple(row for row in reminders if start <= row.date <= end)
    health = quality(selected_logs, reminded_days(selected_reminders))
    names = {engineer.id: engineer.name for engineer in engineers}
    finals = frozenset((row.engineer_id, row.date) for row in logs if row.status in {"submitted", "approved"})
    matrix = tuple(
        {
            "engineer_id": engineer.id,
            "name": engineer.name,
            "cells": tuple(
                {"week": first, "end": last, **week_scores[index].detail["compliance"]}
                for first, last, week_scores in weekly_scores
            ),
        }
        for index, engineer in enumerate(engineers)
    )
    reminder_trends = []
    for first, last in trend_periods:
        sent = tuple(row for row in reminders if first <= row.date <= last and row.result == "sent")
        days = reminded_days(sent)
        reminder_trends.append(
            {
                "week": first,
                "end": last,
                "messages_sent": len(sent),
                "logs_completed": sum(first <= day <= last for _, day in finals),
                "reminded_days": len(days),
                "reminded_final_days": len(days & finals),
                "completed_pct": divide(len(days & finals), len(days), 100),
            }
        )
    return {
        "quality": health,
        "quality_summary": (
            {"key": "compliance", "value": summary(scores)["compliance"]},
            *(
                {"key": key, "value": health[key]}
                for key in ("drafts", "returned", "long_days", "zero_productive", "no_entries")
            ),
            {"key": "reminders_sent", "value": sum(row.result == "sent" for row in selected_reminders)},
            {"key": "reminded_completed", "value": health["reminded_completed_pct"]},
        ),
        "compliance_weeks": tuple(first for first, _, _ in weekly_scores),
        "compliance_matrix": matrix,
        "reminder_trends": tuple(reminder_trends),
        "outstanding_logs": tuple(
            {
                "engineer_id": row.engineer_id,
                "engineer": names[row.engineer_id],
                "date": row.date,
                "status": row.status,
                "hours": row.total_hours,
                "productive_hours": row.productive_hours,
            }
            for row in sorted(selected_logs, key=lambda row: (row.date, row.engineer_id))
            if row.status in {"draft", "returned"}
        ),
        "anomalies": tuple({**row, "engineer": names[row["engineer_id"]]} for row in health["anomalies"]),
    }


def pareto(hours: dict[str, Decimal], productive: frozenset[str]) -> tuple[dict, ...]:
    rows = sorted(
        ((name, value) for name, value in hours.items() if name not in productive), key=lambda row: -row[1]
    )
    total = sum((value for _, value in rows), Decimal(0))
    running = Decimal(0)
    result = []
    for name, value in rows:
        running += value
        result.append({"name": name, "hours": value, "cumulative_pct": divide(running, total, 100)})
    return tuple(result)
