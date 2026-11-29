from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from types import MappingProxyType
from typing import Any, TypedDict

from .calendar import month_shift, team_working_days_in_month
from .facts import ZERO, DayFact, EngineerFact, EntryFact, QualityFact, TargetFact

CORE = ("utilization", "cases_resolved", "open_backlog", "compliance", "training_hours", "escalation_rate")
LEVEL = ("fcr", "aht", "mentorship_hours", "csat", "quality_audit")
SEVERITY = {"on_track": 0, "watch": 1, "needs_support": 2}


class EntryTotals(TypedDict):
    hours_total: Decimal
    hours_productive: Decimal
    hours_case_work: Decimal
    hours_training: Decimal
    hours_mentorship: Decimal
    hours_by_category: dict[str, Decimal]


def entry_totals(entries: tuple[EntryFact, ...]) -> EntryTotals:
    total = productive = case_work = training = mentorship = ZERO
    categories: dict[str, Decimal] = {}
    for entry in entries:
        category, hours = entry.category, entry.hours
        total += hours
        if category.is_productive:
            productive += hours
        if category.group == "case_work":
            case_work += hours
        if category.counts_as_training:
            training += hours
        if category.counts_as_mentorship:
            mentorship += hours
        categories[category.name] = categories.get(category.name, ZERO) + hours
    return {
        "hours_total": total,
        "hours_productive": productive,
        "hours_case_work": case_work,
        "hours_training": training,
        "hours_mentorship": mentorship,
        "hours_by_category": categories,
    }


def divide(numerator: Decimal | int, denominator: Decimal | int, multiplier: int = 1) -> Decimal | None:
    return (
        (Decimal(numerator) / Decimal(denominator) * multiplier).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
        if denominator
        else None
    )


def daily_utilization(productive: Decimal, planned: Decimal) -> Decimal:
    value = divide(productive, planned, 100)
    return value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) if value is not None else Decimal(0)


def status(value: Decimal | int | None, target: TargetFact | None, has_due: bool = True) -> str | None:
    if value is None or target is None or (not has_due and target.kpi not in {"csat", "quality_audit"}):
        return None
    if target.direction == "higher_is_better":
        return "needs_support" if value < target.red else "watch" if value < target.amber else "on_track"
    return "needs_support" if value > target.red else "watch" if value > target.amber else "on_track"


def overall(statuses) -> str | None:
    return max((s for s in statuses if s), key=SEVERITY.__getitem__, default=None)


def resolve_target(
    e: EngineerFact,
    kpi: str,
    targets: tuple[TargetFact, ...],
    start: date,
    end: date,
    factor: Decimal = Decimal(1),
) -> TargetFact | None:
    for scope, owner in (("engineer", e.id), ("role", e.job_role_id), ("team", e.team.id)):
        rows = [
            t
            for t in targets
            if t.active
            and t.kpi == kpi
            and t.scope == scope
            and t.owner_id == owner
            and (t.effective_from is None or t.effective_from <= end)
            and (t.effective_to is None or t.effective_to >= start)
        ]
        if rows:
            latest = max(rows, key=lambda t: t.effective_from or date.min)
            return replace(
                latest,
                **{
                    field: sum(getattr(t, field) for t in rows) / len(rows) * factor
                    for field in ("target", "amber", "red")
                },
            )
    return None


@dataclass(frozen=True)
class Score:
    values: Mapping[str, Decimal | int | None]
    totals: Mapping[str, Decimal | int | None]
    detail: Mapping[str, Mapping[str, Any]]
    overall_status: str | None
    hours_by_category: Mapping[str, Decimal]
    quality_month: date | None

    def payload(self) -> dict:
        def encode(value):
            if isinstance(value, Decimal):
                return str(value)
            if isinstance(value, Mapping):
                return {k: encode(v) for k, v in value.items()}
            return value

        return {
            "values": encode(self.values),
            "totals": encode(self.totals),
            "detail": encode(self.detail),
            "overall_status": self.overall_status,
            "hours_by_category": encode(self.hours_by_category),
            "quality_month": self.quality_month.isoformat() if self.quality_month else None,
        }


def evaluate(
    e: EngineerFact,
    facts: tuple[DayFact, ...],
    targets: tuple[TargetFact, ...],
    quality: tuple[QualityFact, ...],
    start: date,
    end: date,
    lookback: int = 3,
    *,
    include_detail: bool = True,
) -> Score:
    due = []
    logged = 0
    capacity = resolved = new = fcr = escalations = ZERO
    productive = hours = case_work = training = mentorship = ZERO
    latest = None
    categories: dict[str, Decimal] = {}
    for day in facts:
        if day.engineer_id != e.id or not start <= day.date <= end:
            continue
        if day.is_due:
            due.append(day.date)
            logged += day.is_final
            capacity += day.planned_hours
        if not day.is_final:
            continue
        if latest is None or day.date > latest.date:
            latest = day
        resolved += day.cases_resolved
        new += day.new_cases
        fcr += day.fcr_cases
        escalations += day.escalations
        productive += day.hours_productive
        hours += day.hours_total
        case_work += day.hours_case_work
        training += day.hours_training
        mentorship += day.hours_mentorship
        for category, value in day.hours_by_category.items():
            categories[category] = categories.get(category, ZERO) + value

    quality_row = max(
        (q for q in quality if q.engineer_id == e.id and month_shift(end, 1 - lookback) <= q.month <= end),
        key=lambda q: q.month,
        default=None,
    )
    values: dict[str, Decimal | int | None] = {
        "utilization": divide(productive, capacity, 100),
        "cases_resolved": resolved,
        "open_backlog": latest.backlog if latest else None,
        "compliance": divide(logged, len(due), 100),
        "training_hours": training,
        "escalation_rate": divide(escalations, new, 100),
        "fcr": divide(fcr, resolved, 100),
        "aht": divide(case_work, resolved),
        "mentorship_hours": mentorship if due else None,
        "csat": quality_row.csat_pct if quality_row else None,
        "quality_audit": quality_row.quality_audit_pct if quality_row else None,
    }
    monthly_factor = sum(
        (
            Decimal(1) / count
            for day in due
            if include_detail
            if (count := team_working_days_in_month(e.team, day.year, day.month))
        ),
        ZERO,
    )
    detail = {}
    for kpi in CORE + LEVEL if include_detail else ():
        factor = (
            Decimal(len(due)) / 5
            if kpi == "cases_resolved"
            else monthly_factor
            if kpi in {"training_hours", "mentorship_hours"}
            else Decimal(1)
        )
        target = resolve_target(e, kpi, targets, start, end, factor)
        if kpi in LEVEL and target is None:
            continue
        detail[kpi] = MappingProxyType(
            {
                "value": values[kpi],
                "target": target.target if target else None,
                "amber": target.amber if target else None,
                "red": target.red if target else None,
                "direction": target.direction if target else None,
                "factor": factor,
                "status": status(values[kpi], target, bool(due)),
            }
        )
    totals: dict[str, Decimal | int | None] = {
        "days_scheduled": len(due),
        "days_logged": logged,
        "capacity_hours": capacity,
        "logged_hours": hours,
        "productive_hours": productive,
        "case_work_hours": case_work,
        "training_hours": training,
        "mentorship_hours": mentorship,
        "new_cases": new,
        "cases_resolved": resolved,
        "fcr_cases": fcr,
        "backlog_end": values["open_backlog"],
        "escalations": escalations,
        "compliance_pct": values["compliance"],
        "utilization_pct": values["utilization"],
        "escalation_rate_pct": values["escalation_rate"],
        "fcr_pct": values["fcr"],
        "aht_hours": values["aht"],
        "csat_pct": values["csat"],
        "quality_audit_pct": values["quality_audit"],
    }
    return Score(
        MappingProxyType(values),
        MappingProxyType(totals),
        MappingProxyType(detail),
        overall(item["status"] for item in detail.values()),
        MappingProxyType(categories),
        quality_row.month if quality_row else None,
    )


def aggregate(scores: tuple[Score, ...]) -> dict:
    fields = (
        "capacity_hours",
        "productive_hours",
        "logged_hours",
        "case_work_hours",
        "cases_resolved",
        "new_cases",
        "fcr_cases",
        "escalations",
        "days_scheduled",
        "days_logged",
        "training_hours",
    )
    sums = {field: sum((score.totals[field] or ZERO for score in scores), ZERO) for field in fields}
    result = {
        **sums,
        "utilization": divide(sums["productive_hours"], sums["capacity_hours"], 100),
        "compliance": divide(sums["days_logged"], sums["days_scheduled"], 100),
        "fcr": divide(sums["fcr_cases"], sums["cases_resolved"], 100),
        "aht": divide(sums["case_work_hours"], sums["cases_resolved"]),
        "escalation_rate": divide(sums["escalations"], sums["new_cases"], 100),
        "open_backlog": sum((s.values["open_backlog"] or ZERO for s in scores), ZERO),
    }
    for kpi in ("csat", "quality_audit"):
        vals = [value for s in scores if (value := s.values[kpi]) is not None]
        result[kpi] = divide(sum(vals, ZERO), len(vals))
    return result
