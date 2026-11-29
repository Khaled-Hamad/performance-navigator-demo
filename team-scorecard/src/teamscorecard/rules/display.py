from decimal import ROUND_HALF_UP, Decimal

LABELS = {
    "utilization": "Utilization",
    "cases_resolved": "Cases resolved",
    "open_backlog": "Open backlog",
    "compliance": "Compliance",
    "training_hours": "Training hours",
    "escalation_rate": "Escalation rate",
    "fcr": "First contact resolution",
    "aht": "Average handle time",
    "mentorship_hours": "Mentorship hours",
    "csat": "CSAT",
    "quality_audit": "Quality audit score",
    "new_cases": "New cases assigned",
    "cases_worked": "Cases worked",
    "fcr_cases": "Resolved on first contact",
    "backlog": "Open backlog at end of day",
    "escalations": "Escalations raised",
    "collaborations": "Collaborations given",
    "drafts": "Outstanding drafts",
    "returned": "Returned logs",
    "long_days": "Days over 12 hours",
    "zero_productive": "Zero-productive scheduled days",
    "no_entries": "Logs without time entries",
    "reminders_sent": "Reminders sent",
    "reminded_completed": "Reminded logs completed",
}
PERCENTAGES = frozenset(
    {
        "utilization",
        "compliance",
        "escalation_rate",
        "fcr",
        "csat",
        "quality_audit",
        "nonproductive_share",
        "case_work_share",
        "readiness",
        "reminded_completed",
        "cumulative",
        "certified",
        "coverage",
        "share",
        "availability",
    }
)
HOURS = frozenset({"aht", "training_hours", "mentorship_hours", "logged_hours", "productive_hours", "hours"})
ALIASES = {
    "utilization_pct": "utilization",
    "compliance_pct": "compliance",
    "fcr_pct": "fcr",
    "aht_hours": "aht",
    "csat_pct": "csat",
    "quality_audit_pct": "quality_audit",
}


def short_week_label(days_scheduled: int) -> str:
    return f"Short week: {days_scheduled} working days." if days_scheduled < 5 else ""


def label(key: str | None) -> str:
    if not key:
        return "\u2014"
    key = ALIASES.get(key, key)
    return LABELS.get(key, key.replace("_", " ").capitalize())


def metric(value: Decimal | int | str | None, key: str) -> str:
    if value is None or value == "":
        return "\u2014"
    key = ALIASES.get(key, key)
    number = Decimal(value)
    if not number.is_finite():
        raise ValueError("A metric must be finite or explicitly blank.")
    if key in PERCENTAGES:
        return f"{number.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP):.1f}%"
    if key in HOURS or key == "average_gap":
        return format(number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f").rstrip("0").rstrip(
            "."
        ) + (" h" if key in HOURS else "")
    return str(number.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def bullet(kpi: dict) -> dict | None:
    if any(kpi.get(field) is None for field in ("value", "target", "amber", "red")):
        return None
    value, target, amber, red = (Decimal(kpi[field]) for field in ("value", "target", "amber", "red"))
    return {
        "value": value,
        "max": max(Decimal(1), value, target, amber, red) * Decimal("1.1"),
        "low": min(amber, red),
        "high": max(amber, red),
        "optimum": target,
    }
