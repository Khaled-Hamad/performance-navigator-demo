from datetime import time

from django.core.exceptions import ValidationError
from django.db import models

from teamscorecard.core.models import Record


class JobSetting(Record):
    job_code = models.CharField(max_length=20, unique=True)
    enabled = models.BooleanField(default=False)
    params = models.JSONField(default=dict)

    def clean(self):
        if self.job_code not in {f"F{i}" for i in range(1, 11)} | {"housekeeping"}:
            raise ValidationError("Unknown job code.")
        if not isinstance(self.params, dict) or set(self.params) != {"time"}:
            raise ValidationError({"params": "Use a JSON object with one time field."})
        value = self.params["time"]
        if self.job_code in {"F2", "F7", "F8"}:
            if value != {"F2": "team", "F7": "event", "F8": "manual"}[self.job_code]:
                raise ValidationError(
                    {"params": "This job uses its team time or an explicit event, not a clock override."}
                )
        else:
            try:
                time.fromisoformat(value)
            except (TypeError, ValueError) as error:
                raise ValidationError({"params": "Set time to a valid HH:MM wall-clock value."}) from error


class JobRun(Record):
    job_code = models.CharField(max_length=20)
    team = models.ForeignKey("org.SupportTeam", null=True, on_delete=models.SET_NULL)
    run_date = models.DateField()
    slot = models.CharField(max_length=100)
    status = models.CharField(max_length=12, default="queued")
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    summary = models.JSONField(default=dict)
    error_id = models.UUIDField(null=True)
    error_text = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["job_code", "team", "run_date", "slot"], nulls_distinct=False, name="job_slot_unique"
            )
        ]
        indexes = [models.Index(fields=["job_code", "run_date"])]
