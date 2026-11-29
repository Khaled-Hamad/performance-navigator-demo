import uuid

from django.conf import settings
from django.db import models


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        abstract = True


class Versioned(Record):
    version = models.PositiveIntegerField(default=1)

    class Meta:
        abstract = True


class Reference(Record):
    name = models.CharField(max_length=180, unique=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        abstract = True
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


class DataRevision(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    token = models.UUIDField(default=uuid.uuid4, editable=False)


class AppSetting(Record):
    key = models.CharField(max_length=80, unique=True)
    value = models.JSONField()

    def clean(self):
        import re

        from django.core.exceptions import ValidationError

        from .defaults import DEFAULTS

        if self.key not in DEFAULTS:
            return
        expected = DEFAULTS[self.key]
        if type(self.value) is not type(expected):
            raise ValidationError({"value": "Keep the documented setting value type."})
        if isinstance(self.value, int) and not 1 <= self.value <= 3650:
            raise ValidationError({"value": "Choose a positive value within the supported limit."})
        if (
            self.key in {"MAX_DAY_HOURS", "WARN_DAY_HOURS"}
            and isinstance(self.value, int)
            and self.value > 16
        ):
            raise ValidationError({"value": "Hours cannot exceed the 16-hour safety cap."})
        if (
            self.key == "CASE_NUMBER_PATTERN"
            and isinstance(self.value, str)
            and not re.fullmatch(r"\^\[[A-Za-z0-9\\-]+\]\{[0-9]{1,2},[0-9]{1,2}\}\$", self.value)
        ):
            raise ValidationError(
                {
                    "value": "Use an anchored character class with bounded lengths, for example ^[A-Za-z0-9-]{6,30}$."
                }
            )
        if self.key == "CASE_NUMBER_PATTERN" and isinstance(self.value, str):
            try:
                re.compile(self.value)
                bounds = re.search(r"\{(\d+),(\d+)\}\$", self.value)
                if bounds is None or not 1 <= int(bounds[1]) <= int(bounds[2]) <= 30:
                    raise ValueError("Invalid bounds.")
            except (re.error, ValueError) as error:
                raise ValidationError(
                    {"value": "Use a valid case-number pattern with lengths from 1 to 30."}
                ) from error
        if self.key in {"MAX_DAY_HOURS", "WARN_DAY_HOURS"}:
            from .defaults import setting

            maximum = self.value if self.key == "MAX_DAY_HOURS" else setting("MAX_DAY_HOURS")
            warning = self.value if self.key == "WARN_DAY_HOURS" else setting("WARN_DAY_HOURS")
            if not isinstance(maximum, int) or not isinstance(warning, int):
                raise ValidationError({"value": "Both day-hour thresholds must be integers."})
            if warning > maximum:
                raise ValidationError({"value": "The warning threshold cannot exceed the maximum day hours."})


class DefaultsConfirmation(Record):
    key = models.CharField(max_length=80, unique=True)
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    confirmed_at = models.DateTimeField(auto_now=True)
    value_snapshot = models.JSONField()


class RequestLimit(models.Model):
    key = models.CharField(max_length=64)
    slot = models.BigIntegerField()
    count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["key", "slot"], name="request_limit_slot_unique")]
