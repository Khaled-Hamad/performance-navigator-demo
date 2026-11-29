import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .facts import EntryInput as EntryInput
from .facts import ReviewFact

EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
CASE_PATTERN = r"^[A-Za-z0-9-]{6,30}$"


def review_flags(
    day: ReviewFact,
    warn_hours: Decimal = Decimal(12),
    max_hours: Decimal = Decimal(16),
    case_pattern: str = CASE_PATTERN,
) -> tuple[str, ...]:
    flags = []
    if day.blockers.strip():
        flags.append("Blockers noted")
    if day.total_hours > warn_hours:
        flags.append(f"Over {warn_hours} hours")
    if day.total_hours < day.planned_hours:
        flags.append("Less than planned")
    if day.fcr_cases > day.cases_resolved:
        flags.append("First-contact problem")
    checked = validate_day(
        list(day.entries),
        day.cases_resolved,
        day.fcr_cases,
        day.highlights,
        day.blockers,
        True,
        max_hours,
        warn_hours,
        case_pattern,
    )
    return tuple(dict.fromkeys((*flags, *checked.errors)))


@dataclass(frozen=True)
class ValidationResult:
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    total: Decimal
    productive: Decimal


def quarter_hours(value: Decimal) -> Decimal:
    if not value.is_finite():
        raise ValueError("Hours must be finite.")
    return (value * 4).quantize(Decimal(1), rounding=ROUND_HALF_UP) / 4


def validate_text(text: str, limit: int) -> tuple[str, ...]:
    errors = []
    if len(text) > limit:
        errors.append(f"Text must be at most {limit} characters.")
    if EMAIL.search(text):
        errors.append("Remove the email address - no customer personal data here.")
    return tuple(errors)


def editable_date(day: date, today: date, backfill: int, approved: bool) -> bool:
    return not approved and 0 <= (today - day).days <= backfill


def validate_day(
    entries: list[EntryInput],
    resolved: int,
    fcr: int,
    highlights: str,
    blockers: str,
    submit: bool = False,
    max_hours: Decimal = Decimal(16),
    warn_hours: Decimal = Decimal(12),
    case_pattern: str = CASE_PATTERN,
) -> ValidationResult:
    errors = list(validate_text(highlights, 2000) + validate_text(blockers, 2000))
    warnings: list[str] = []
    total = productive = Decimal(0)
    if fcr > resolved:
        errors.append("Resolved on first contact cannot exceed cases resolved.")
    for entry in entries:
        if not entry.hours.is_finite() or not Decimal("0.25") <= entry.hours <= 16 or entry.hours * 4 % 1:
            errors.append("Hours must be 0.25-16 in quarter-hour steps.")
            continue
        total += entry.hours
        if entry.productive:
            productive += entry.hours
        errors.extend(validate_text(entry.notes, 400))
        if entry.case_number and not re.fullmatch(case_pattern, entry.case_number):
            errors.append("Enter a valid case number (case numbers only).")
        if entry.requires_case and not entry.case_number:
            (errors if submit else warnings).append("A case number is required for case work.")
    if total > max_hours:
        errors.append(f"A day cannot exceed {max_hours} hours.")
    elif total > warn_hours:
        warnings.append(f"This day has more than {warn_hours} hours.")
    if submit and not total:
        errors.append("Add hours before submitting.")
    return ValidationResult(tuple(errors), tuple(warnings), total, productive)
