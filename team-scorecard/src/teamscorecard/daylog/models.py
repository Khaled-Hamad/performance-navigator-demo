import pghistory
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from teamscorecard.core.models import Record, Versioned
from teamscorecard.org.models import PersonalQuerySet, choices, hours_field


@pghistory.track()
class DailyLog(Versioned):
    engineer = models.ForeignKey("org.Engineer", on_delete=models.CASCADE)
    log_date = models.DateField()
    status = models.CharField(
        max_length=10, choices=choices("draft submitted returned approved"), default="draft"
    )
    planned_hours = hours_field(default=8)
    new_cases = models.PositiveIntegerField(default=0)
    cases_worked = models.PositiveIntegerField(default=0)
    cases_resolved = models.PositiveIntegerField(default=0)
    fcr_cases = models.PositiveIntegerField(default=0)
    backlog = models.PositiveIntegerField(default=0)
    escalations = models.PositiveIntegerField(default=0)
    collaborations = models.PositiveIntegerField(default=0)
    total_hours = hours_field()
    productive_hours = hours_field()
    utilization_pct = models.DecimalField(max_digits=7, decimal_places=1, default=0)
    highlights = models.TextField(max_length=2000, blank=True)
    blockers = models.TextField(max_length=2000, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.TextField(max_length=400, blank=True)
    objects = PersonalQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["engineer", "log_date"], name="daily_engineer_date_unique"),
            models.CheckConstraint(
                condition=Q(fcr_cases__lte=F("cases_resolved")), name="fcr_not_above_resolved"
            ),
            models.CheckConstraint(
                condition=Q(total_hours__gte=0, total_hours__lte=24), name="day_hours_range"
            ),
            models.CheckConstraint(
                condition=Q(status__in=["draft", "submitted", "returned", "approved"]),
                name="daily_status_valid",
            ),
        ]
        indexes = [models.Index(fields=["status", "log_date"])]
        ordering = ["-log_date"]


@pghistory.track(pghistory.InsertEvent(), pghistory.UpdateEvent(), pghistory.DeleteEvent())
class TimeEntry(Record):
    entry_no = models.CharField(max_length=40, unique=True, editable=False)
    daily_log = models.ForeignKey(DailyLog, on_delete=models.CASCADE, related_name="entries")
    engineer = models.ForeignKey("org.Engineer", on_delete=models.CASCADE)
    entry_date = models.DateField()
    category = models.ForeignKey("org.WorkCategory", on_delete=models.PROTECT)
    hours = models.DecimalField(max_digits=4, decimal_places=2)
    case_number = models.CharField(max_length=30, blank=True)
    severity = models.CharField(max_length=5, choices=choices("sev_a sev_b sev_c"), blank=True)
    workload = models.ForeignKey("org.Workload", null=True, blank=True, on_delete=models.PROTECT)
    notes = models.TextField(max_length=400, blank=True)
    objects = PersonalQuerySet.as_manager()

    def clean(self):
        if self.engineer_id != self.daily_log.engineer_id or self.entry_date != self.daily_log.log_date:
            raise ValidationError("Entry engineer and date must match its daily log.")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(hours__gte=0.25, hours__lte=16), name="entry_hours_range")
        ]
        indexes = [models.Index(fields=["engineer", "entry_date"])]
