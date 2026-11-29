from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from teamscorecard.accounts.policy import managed_teams, require
from teamscorecard.core.defaults import setting
from teamscorecard.org.models import Engineer, WorkCategory
from teamscorecard.rules.calendar import team_today
from teamscorecard.rules.engine import daily_utilization
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.validation import (
    EntryInput,
    editable_date,
    quarter_hours,
    validate_day,
    validate_text,
)

from .models import DailyLog, TimeEntry

COUNTERS = (
    "new_cases",
    "cases_worked",
    "cases_resolved",
    "fcr_cases",
    "backlog",
    "escalations",
    "collaborations",
)


class StaleRecord(ValidationError):
    pass


def check_version(obj, expected):
    if obj.version != expected:
        raise StaleRecord("This day changed since you opened it - reload.")


def normalize_entries(raw_entries):
    if len(raw_entries) > 100:
        raise ValidationError("A day supports at most 100 time entries.")
    categories = {str(c.pk): c for c in WorkCategory.objects.filter(is_active=True)}
    entries = []
    for raw in raw_entries:
        category = categories.get(str(raw["category_id"]))
        if category is None:
            raise ValidationError("Choose an active work category.")
        hours = quarter_hours(Decimal(str(raw["hours"])))
        if hours == 0:
            continue
        entries.append(
            EntryInput(
                str(category.pk),
                hours,
                category.is_productive,
                category.requires_case,
                raw.get("case_number", "").strip(),
                raw.get("notes", ""),
                raw.get("severity", ""),
                str(raw.get("workload_id", "") or ""),
            )
        )
    return entries


def validate_log(log, entries, submit):
    result = validate_day(
        entries,
        log.cases_resolved,
        log.fcr_cases,
        log.highlights,
        log.blockers,
        submit,
        Decimal(setting("MAX_DAY_HOURS")),
        Decimal(setting("WARN_DAY_HOURS")),
        setting("CASE_NUMBER_PATTERN"),
    )
    if result.errors:
        raise ValidationError(list(result.errors))
    return result


@transaction.atomic
def save_day(
    user, engineer, day, expected_version, counters, raw_entries, highlights="", blockers="", submit=False
):
    require(user, "write", engineer)
    Engineer.objects.select_for_update().get(pk=engineer.pk)
    log = DailyLog.objects.select_for_update().filter(engineer=engineer, log_date=day).first()
    repo = Repository([engineer], day, day)
    today = team_today(repo.engineers[str(engineer.pk)].team, timezone.now())
    reviewer = managed_teams(user).filter(pk=engineer.team_id).exists() and engineer.user_id != user.pk
    if reviewer and not editable_date(day, today, setting("REVIEW_WINDOW_DAYS"), False):
        raise PermissionDenied("This date is outside the review window.")
    if not reviewer and not editable_date(
        day, today, setting("BACKFILL_DAYS"), bool(log and log.status == "approved")
    ):
        raise PermissionDenied("This date is outside the editing window or has been approved.")
    if log and log.status == "approved":
        raise PermissionDenied("Reopen the approved day before editing it.")
    if log:
        check_version(log, expected_version)
    elif expected_version != 0:
        raise StaleRecord("This day changed since you opened it - reload.")
    else:
        log = DailyLog(
            engineer=engineer, log_date=day, planned_hours=repo.day_facts(engineer.pk)[0].planned_hours
        )
    for field in COUNTERS:
        value = counters.get(field, 0)
        if not isinstance(value, int) or value < 0 or value > 100000:
            raise ValidationError(f"{field.replace('_', ' ')} must be between 0 and 100000.")
        setattr(log, field, value)
    log.highlights, log.blockers = highlights, blockers
    entries = normalize_entries(raw_entries)
    result = validate_log(log, entries, submit)
    log.total_hours, log.productive_hours = result.total, result.productive
    log.utilization_pct = daily_utilization(result.productive, log.planned_hours)
    log.status = "submitted" if submit else "returned" if log.status in {"returned", "submitted"} else "draft"
    if submit:
        log.submitted_at = timezone.now()
    log.version += 1
    log.updated_by = user
    if reviewer:
        log.reviewed_by, log.reviewed_at = user, timezone.now()
    log.full_clean()
    log.save()
    TimeEntry.objects.filter(daily_log=log).delete()
    for entry in entries:
        row = TimeEntry(
            daily_log=log,
            engineer=engineer,
            entry_date=day,
            category_id=entry.category_id,
            hours=entry.hours,
            case_number=entry.case_number,
            notes=entry.notes,
            severity=entry.severity,
            workload_id=entry.workload_id or None,
            created_by=user,
            updated_by=user,
        )
        # A PostgreSQL sequence assigns entry_no; the database also checks denormalisation.
        row.full_clean(exclude=["entry_no"])
        row.save()
    return log, result.warnings


@transaction.atomic
def review_day(user, log_id, action, expected_version, comment=""):
    if action not in {"approve", "return", "reopen"}:
        raise ValidationError("Choose approve, return or reopen.")
    log = (
        DailyLog.objects.visible_to(user)
        .select_for_update(of=("self",))
        .select_related("engineer")
        .get(pk=log_id)
    )
    require(user, action, log)
    check_version(log, expected_version)
    if not editable_date(
        log.log_date,
        team_today(Repository.team_fact(log.engineer.team), timezone.now()),
        setting("REVIEW_WINDOW_DAYS"),
        False,
    ):
        raise PermissionDenied("This day is outside the review window.")
    if validate_text(comment, 400):
        raise ValidationError(list(validate_text(comment, 400)))
    if action in {"return", "reopen"} and not comment.strip():
        raise ValidationError("Add a comment so the engineer knows what to change.")
    if action == "approve":
        if log.status != "submitted":
            raise ValidationError("Only a submitted day can be approved.")
        entries = [
            EntryInput(
                str(r.category_id),
                r.hours,
                r.category.is_productive,
                r.category.requires_case,
                r.case_number,
                r.notes,
            )
            for r in log.entries.select_related("category")
        ]
        result = validate_log(log, entries, True)
        log.total_hours, log.productive_hours = result.total, result.productive
        log.utilization_pct = daily_utilization(result.productive, log.planned_hours)
        log.status = "approved"
    elif action == "return" and log.status == "submitted":
        log.status = "returned"
    elif action == "reopen" and log.status == "approved":
        log.status = "returned"
    else:
        raise ValidationError("This record is no longer in the expected state.")
    log.reviewed_by, log.reviewed_at, log.review_comment = user, timezone.now(), comment
    log.version += 1
    log.updated_by = user
    log.save()
    return log
