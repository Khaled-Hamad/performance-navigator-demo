import csv
import io
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from teamscorecard.accounts.models import SecurityEvent
from teamscorecard.accounts.policy import require
from teamscorecard.accounts.services import lock_account_administration, offboard_engineer
from teamscorecard.daylog.services import check_version
from teamscorecard.org.models import (
    Engineer,
    JobRole,
    PublicHoliday,
    ShiftTemplate,
    SkillArea,
    SupportTeam,
    Workload,
)
from teamscorecard.rules.validation import validate_text
from teamscorecard.schedule.models import ScheduleDay
from teamscorecard.scorecards.models import QualityScore

from .models import ImportBatch

COLUMNS = {
    "engineers": (
        "full_name",
        "email",
        "team",
        "job_role",
        "default_shift",
        "work_mode",
        "primary_queue",
        "start_date",
        "left_on",
        "capacity_hours",
        "career_level",
        "depth_area",
    ),
    "schedules": ("engineer_email", "date", "availability", "planned_hours", "shift", "notes"),
    "holidays": ("name", "date", "office", "half_day"),
    "quality": (
        "engineer_email",
        "month",
        "csat_pct",
        "csat_responses",
        "quality_audit_pct",
        "audits",
        "source",
        "notes",
    ),
}


def named(model, name, optional=False):
    if not name and optional:
        return None
    result = model.objects.filter(name=name).first()
    if result is None:
        raise ValidationError(f"Unknown {model._meta.verbose_name}; use an existing exact name.")
    return result


def resolve(kind, values):
    if kind == "engineers":
        existing = Engineer.objects.filter(email__iexact=values["email"]).first()
        instance = existing or Engineer()
        for name in ("full_name", "email", "work_mode", "career_level"):
            setattr(instance, name, values.get(name, ""))
        for name, model, optional in (
            ("team", SupportTeam, False),
            ("job_role", JobRole, False),
            ("default_shift", ShiftTemplate, True),
            ("primary_queue", Workload, True),
            ("depth_area", SkillArea, True),
        ):
            setattr(instance, name, named(model, values.get(name, ""), optional))
        for name in ("start_date", "left_on"):
            setattr(instance, name, date.fromisoformat(values[name]) if values.get(name) else None)
        instance.capacity_hours = Decimal(values["capacity_hours"]) if values.get("capacity_hours") else None
    elif kind == "holidays":
        key = {name: values[name] for name in ("name", "office")}
        key["date"] = date.fromisoformat(values["date"])
        existing = PublicHoliday.objects.filter(**key).first()
        instance = existing or PublicHoliday(**key)
        if values.get("half_day", "").lower() not in {"", "true", "false"}:
            raise ValidationError("half_day must be true or false.")
        instance.half_day = values.get("half_day", "").lower() == "true"
    else:
        engineer = Engineer.objects.filter(email__iexact=values["engineer_email"]).first()
        if engineer is None:
            raise ValidationError("Unknown engineer email.")
        if kind == "schedules":
            day = date.fromisoformat(values["date"])
            existing = ScheduleDay.objects.filter(engineer=engineer, date=day).first()
            instance = existing or ScheduleDay(engineer=engineer, date=day)
            instance.availability = values["availability"]
            instance.planned_hours = Decimal(values["planned_hours"])
            instance.shift = named(ShiftTemplate, values.get("shift", ""), True)
            instance.notes = values.get("notes", "")
            instance.source = "bulk_import"
        else:
            month = date.fromisoformat(values["month"] + "-01")
            if QualityScore.objects.filter(engineer=engineer, month=month).exists():
                raise ValidationError("A quality score already exists for this engineer and month.")
            existing = None
            instance = QualityScore(engineer=engineer, month=month)
            for name in ("csat_pct", "quality_audit_pct"):
                setattr(instance, name, Decimal(values[name]) if values.get(name) else None)
            for name in ("csat_responses", "audits"):
                setattr(instance, name, int(values[name]) if values.get(name) else None)
            instance.source = values.get("source", "") or "CSV import"
            instance.notes = values.get("notes", "")
        errors = validate_text(values.get("notes", ""), 400)
        if errors:
            raise ValidationError(list(errors))
    instance.full_clean()
    return instance, existing is not None


@transaction.atomic
def preview(user, kind, text, file_name):
    require(user, "admin")
    if kind not in COLUMNS:
        raise ValidationError("Unknown import type.")
    if len(text.encode("utf-8")) > 2 * 1024 * 1024:
        raise ValidationError("CSV imports cannot exceed 2 MiB.")
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if (
        not reader.fieldnames
        or set(reader.fieldnames) - set(COLUMNS[kind])
        or len(set(reader.fieldnames)) != len(reader.fieldnames)
    ):
        raise ValidationError("The CSV has unknown, missing or duplicate headers. Use the template.")
    payload, errors, identities = [], [], set()
    for number, row in enumerate(reader, 2):
        if number > 5001:
            raise ValidationError("Import at most 5,000 rows per batch.")
        try:
            if None in row or any(value is None for value in row.values()):
                raise ValidationError("The number of CSV values does not match the header.")
            instance, exists = resolve(kind, row)
            identity = (
                (instance.__class__.__name__, str(instance.pk))
                if exists
                else (
                    instance.__class__.__name__,
                    str(getattr(instance, "engineer_id", "")),
                    str(getattr(instance, "email", "")),
                    str(getattr(instance, "date", "")),
                    str(getattr(instance, "month", "")),
                    str(getattr(instance, "office", "")),
                    str(getattr(instance, "name", "")),
                )
            )
            if identity in identities:
                raise ValidationError("Duplicate record in this CSV.")
            identities.add(identity)
            payload.append(
                {
                    "row": number,
                    "values": row,
                    "id": str(instance.pk) if exists else None,
                    "version": instance.version if exists else 0,
                    "leave_override": isinstance(instance, ScheduleDay)
                    and instance.leave_request_id is not None,
                }
            )
        except (ValidationError, ValueError, ArithmeticError, KeyError) as error:
            errors.append(
                {
                    "row": number,
                    "error": "; ".join(error.messages)
                    if isinstance(error, ValidationError)
                    else "Missing or malformed field; check the CSV template.",
                }
            )
    batch = ImportBatch.objects.create(
        kind=kind,
        file_name=file_name[:180],
        rows_ok=len(payload),
        rows_failed=len(errors),
        payload=payload,
        errors=errors,
        created_by=user,
    )
    SecurityEvent.objects.create(
        user=user, event="import_preview", detail={"batch_id": str(batch.pk), "kind": kind}
    )
    return batch


@transaction.atomic
def apply(user, batch_id, confirm_leave_override=False):
    require(user, "admin")
    batch = ImportBatch.objects.select_for_update().get(pk=batch_id, created_by=user)
    if batch.state != "preview" or batch.rows_failed or not batch.rows_ok:
        raise ValidationError("Only a non-empty, error-free preview can be imported once.")
    if batch.kind == "engineers":
        lock_account_administration()
    ordered = (
        sorted(
            batch.payload, key=lambda item: (item["values"]["engineer_email"].lower(), item["values"]["date"])
        )
        if batch.kind == "schedules"
        else batch.payload
    )
    for item in ordered:
        instance, exists = resolve(batch.kind, item["values"])
        if bool(item["id"]) != exists or exists and str(instance.pk) != item["id"]:
            raise ValidationError(f"Row {item['row']} changed after preview; preview again.")
        if isinstance(instance, ScheduleDay):
            Engineer.objects.select_for_update().get(pk=instance.engineer_id)
            if instance.leave_request_id and not confirm_leave_override:
                raise ValidationError(
                    f"Row {item['row']} overrides approved leave; explicitly confirm the override."
                )
        if exists:
            locked = type(instance).objects.select_for_update().get(pk=instance.pk)
            check_version(locked, item["version"])
            instance.version = locked.version + 1
        instance.updated_by = user
        try:
            if isinstance(instance, Engineer):
                offboard_engineer(user, instance)
            instance.save()
        except IntegrityError as error:
            raise ValidationError(
                f"Row {item['row']} conflicts with an existing record; preview again."
            ) from error
    batch.state = "applied"
    batch.payload = []
    batch.save()
    SecurityEvent.objects.create(
        user=user, event="import_applied", detail={"batch_id": str(batch.pk), "rows": batch.rows_ok}
    )
    return batch
