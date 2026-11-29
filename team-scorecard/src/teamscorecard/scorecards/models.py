import pghistory
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from teamscorecard.core.models import Record
from teamscorecard.org.models import PersonalQuerySet, choices


def metric():
    return models.DecimalField(max_digits=16, decimal_places=6, null=True, blank=True)


class WeeklyScorecard(Record):
    engineer = models.ForeignKey("org.Engineer", on_delete=models.CASCADE)
    week_start = models.DateField()
    week_end = models.DateField()
    days_scheduled = models.PositiveIntegerField(default=0)
    days_logged = models.PositiveIntegerField(default=0)
    compliance_pct = metric()
    capacity_hours = metric()
    logged_hours = metric()
    productive_hours = metric()
    utilization_pct = metric()
    case_work_hours = metric()
    training_hours = metric()
    mentorship_hours = metric()
    new_cases = models.PositiveIntegerField(default=0)
    cases_resolved = models.PositiveIntegerField(default=0)
    fcr_cases = models.PositiveIntegerField(default=0)
    backlog_end = models.PositiveIntegerField(null=True, blank=True)
    escalations = models.PositiveIntegerField(default=0)
    escalation_rate_pct = metric()
    fcr_pct = metric()
    aht_hours = metric()
    csat_pct = metric()
    quality_audit_pct = metric()
    overall_status = models.CharField(max_length=14, blank=True)
    kpi_detail = models.JSONField(default=dict)
    manager_comment = models.TextField(max_length=400, blank=True)
    acknowledged = models.BooleanField(default=False)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    engine_version = models.CharField(max_length=30)
    computed_at = models.DateTimeField()
    objects = PersonalQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["engineer", "week_start"], name="snapshot_engineer_week_unique")
        ]


@pghistory.track()
class QualityScore(Record):
    engineer = models.ForeignKey("org.Engineer", on_delete=models.CASCADE)
    month = models.DateField()
    csat_pct = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    csat_responses = models.PositiveIntegerField(null=True, blank=True)
    quality_audit_pct = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    audits = models.PositiveIntegerField(null=True, blank=True)
    source = models.CharField(max_length=100, default="Manual")
    notes = models.TextField(max_length=400, blank=True)
    objects = PersonalQuerySet.as_manager()

    def __str__(self):
        return f"{self.engineer.alias or self.engineer.full_name} - {str(self.month)[:7]}"

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["engineer", "month"], name="quality_engineer_month_unique"),
            models.CheckConstraint(condition=Q(month__day=1), name="quality_month_first"),
            *[
                models.CheckConstraint(
                    condition=Q(**{f"{f}__isnull": True}) | Q(**{f"{f}__gte": 0, f"{f}__lte": 100}),
                    name=f"quality_{f}_range",
                )
                for f in ["csat_pct", "quality_audit_pct"]
            ],
        ]


@pghistory.track()
class CoachingNote(Record):
    engineer = models.ForeignKey("org.Engineer", on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    date = models.DateField()
    title = models.CharField(max_length=200)
    type = models.CharField(
        max_length=20, choices=choices("one_on_one coaching recognition feedback development_plan")
    )
    summary = models.TextField(max_length=20000)
    agreed_actions = models.TextField(max_length=4000, blank=True)
    follow_up_date = models.DateField(null=True, blank=True)
    shared_with_engineer = models.BooleanField(default=False)
    objects = PersonalQuerySet.as_manager()
