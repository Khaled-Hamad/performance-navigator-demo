from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pghistory
from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from teamscorecard.core.models import Record, Reference


def choices(values):
    return [(v, v.replace("_", " ").capitalize()) for v in values.split()]


KPI = choices(
    "utilization cases_resolved open_backlog compliance training_hours escalation_rate csat quality_audit fcr aht mentorship_hours"
)
LEVEL = choices("l1 l2 l3")
EVIDENCE = choices("certification kpi_record case_study mentoring knowledge_article panel_defence other")


def valid_zone(value):
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValidationError("Choose an IANA time zone.") from exc


def hours_field(default=0, null=False, max_digits=5):
    return models.DecimalField(
        max_digits=max_digits,
        decimal_places=2,
        default=default,
        null=null,
        blank=null,
        validators=[MinValueValidator(0), MaxValueValidator(24)],
    )


class JobRole(Reference):
    is_lead = models.BooleanField(default=False)


class ShiftTemplate(Reference):
    start = models.TimeField(null=True, blank=True)
    end = models.TimeField(null=True, blank=True)
    hours = hours_field(default=8)


class Workload(Reference):
    pass


class SkillArea(Reference):
    pass


class CertTrack(Reference):
    pass


class SupportTeam(Reference):
    office = models.CharField(max_length=100)
    time_zone = models.CharField(max_length=80, validators=[valid_zone])
    work_week = models.CharField(max_length=12, choices=choices("sun_thu mon_fri custom"), default="sun_thu")
    working_days = ArrayField(
        models.SmallIntegerField(validators=[MinValueValidator(0), MaxValueValidator(6)]),
        default=list,
        blank=True,
    )
    standard_hours = hours_field(default=8)
    reminder_time = models.TimeField(default="15:30")
    escalation_days = models.PositiveSmallIntegerField(default=2, validators=[MaxValueValidator(30)])
    reminder_channel = models.CharField(
        max_length=12, choices=choices("push email push_email chat chat_email"), default="push_email"
    )
    min_staffing = models.PositiveSmallIntegerField(default=3)
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    technical_advisor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    def clean(self):
        if self.work_week == "custom" and not self.working_days:
            raise ValidationError({"working_days": "Select at least one working day."})
        for field in ("manager", "technical_advisor"):
            user = getattr(self, field)
            if user and not user.groups.filter(name="team_manager").exists():
                raise ValidationError({field: "Choose a user with the Team Manager role."})

    class Meta(Reference.Meta):
        constraints = [
            models.CheckConstraint(
                condition=Q(standard_hours__gte=0, standard_hours__lte=24), name="team_hours_range"
            ),
            models.CheckConstraint(condition=Q(escalation_days__lte=30), name="team_escalation_range"),
        ]


class WorkCategory(Reference):
    group = models.CharField(max_length=12, choices=choices("case_work non_case enablement shrinkage leave"))
    is_productive = models.BooleanField(default=False)
    is_available = models.BooleanField(default=True)
    requires_case = models.BooleanField(default=False)
    counts_as_training = models.BooleanField(default=False)
    counts_as_mentorship = models.BooleanField(default=False)
    counts_as_escalation = models.BooleanField(default=False)
    colour = models.CharField(
        max_length=7, default="#0F6CBD", validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$")]
    )


class PublicHoliday(Record):
    name = models.CharField(max_length=180)
    date = models.DateField()
    office = models.CharField(max_length=100)
    half_day = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["office", "date", "name"], name="holiday_unique")]


class Skill(Reference):
    area = models.ForeignKey(SkillArea, on_delete=models.PROTECT)
    description = models.TextField(blank=True, max_length=2000)
    is_critical = models.BooleanField(default=False)
    min_coverage = models.PositiveSmallIntegerField(null=True, blank=True)


class PersonalQuerySet(models.QuerySet):
    def visible_to(self, user):
        from teamscorecard.accounts.policy import visible_personal

        return visible_personal(self, user)


@pghistory.track()
class Engineer(Record):
    full_name = models.CharField(max_length=180)
    email = models.EmailField(unique=True, null=True, blank=True)
    alias = models.CharField(max_length=50, blank=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    team = models.ForeignKey(SupportTeam, on_delete=models.PROTECT)
    job_role = models.ForeignKey(JobRole, on_delete=models.PROTECT)
    default_shift = models.ForeignKey(ShiftTemplate, null=True, blank=True, on_delete=models.PROTECT)
    work_mode = models.CharField(max_length=8, choices=choices("office hybrid remote"), default="office")
    primary_queue = models.ForeignKey(Workload, null=True, blank=True, on_delete=models.PROTECT)
    start_date = models.DateField(null=True, blank=True)
    left_on = models.DateField(null=True, blank=True)
    capacity_hours = hours_field(default=None, null=True)
    career_level = models.CharField(max_length=2, choices=LEVEL, blank=True)
    depth_area = models.ForeignKey(SkillArea, null=True, blank=True, on_delete=models.PROTECT)
    is_active = models.BooleanField(default=True)
    is_sample = models.BooleanField(default=False, editable=False)
    objects = PersonalQuerySet.as_manager()

    def clean(self):
        if self.is_active and not self.email:
            raise ValidationError({"email": "Active engineers require a work email for account linking."})
        if self.user and (not self.email or self.user.email.lower() != self.email.lower()):
            raise ValidationError({"email": "Engineer email must match the linked account."})

    def __str__(self):
        return self.full_name

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="engineer_email_ci_unique"),
            models.CheckConstraint(
                condition=Q(left_on__isnull=True)
                | Q(start_date__isnull=True)
                | Q(left_on__gte=models.F("start_date")),
                name="employment_dates",
            ),
            models.CheckConstraint(
                condition=Q(capacity_hours__isnull=True) | Q(capacity_hours__gte=0, capacity_hours__lte=24),
                name="engineer_capacity_range",
            ),
        ]


class KpiTarget(Reference):
    name = models.CharField(max_length=180)
    kpi = models.CharField(max_length=24, choices=KPI)
    scope = models.CharField(max_length=8, choices=choices("team role engineer"))
    team = models.ForeignKey(SupportTeam, null=True, blank=True, on_delete=models.CASCADE)
    job_role = models.ForeignKey(JobRole, null=True, blank=True, on_delete=models.CASCADE)
    engineer = models.ForeignKey(Engineer, null=True, blank=True, on_delete=models.CASCADE)
    target = models.DecimalField(max_digits=10, decimal_places=2)
    amber = models.DecimalField(max_digits=10, decimal_places=2)
    red = models.DecimalField(max_digits=10, decimal_places=2)
    direction = models.CharField(max_length=20, choices=choices("higher_is_better lower_is_better"))
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)

    class Meta(Reference.Meta):
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(scope="team", team__isnull=False, job_role__isnull=True, engineer__isnull=True)
                    | Q(scope="role", team__isnull=True, job_role__isnull=False, engineer__isnull=True)
                    | Q(scope="engineer", team__isnull=True, job_role__isnull=True, engineer__isnull=False)
                ),
                name="target_scope_consistent",
            ),
            models.CheckConstraint(
                condition=Q(effective_to__isnull=True)
                | Q(effective_from__isnull=True)
                | Q(effective_to__gte=models.F("effective_from")),
                name="target_dates",
            ),
            models.CheckConstraint(
                condition=Q(target__gte=0, amber__gte=0, red__gte=0)
                & (
                    Q(direction="higher_is_better", target__gte=models.F("amber"), amber__gte=models.F("red"))
                    | Q(
                        direction="lower_is_better", target__lte=models.F("amber"), amber__lte=models.F("red")
                    )
                ),
                name="target_threshold_order",
            ),
        ]


class LadderRequirement(Reference):
    name = models.CharField(max_length=180)
    level = models.CharField(max_length=2, choices=LEVEL)
    evidence_type = models.CharField(max_length=20, choices=EVIDENCE)
    mandatory = models.BooleanField(default=True)
    description = models.TextField(blank=True, max_length=2000)
    accepted_exam_codes = ArrayField(models.CharField(max_length=30), default=list, blank=True)

    class Meta(Reference.Meta):
        constraints = [models.UniqueConstraint(fields=["level", "name"], name="ladder_natural_key")]
