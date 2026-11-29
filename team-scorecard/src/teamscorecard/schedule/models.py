import pghistory
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from teamscorecard.core.models import Versioned
from teamscorecard.org.models import PersonalQuerySet, choices, hours_field
from teamscorecard.rules.calendar import WORKING_AVAILABILITY, schedule_state

WORKING = WORKING_AVAILABILITY
PRIVATE = ("annual_leave", "sick_leave", "comp_off")
AVAILABILITY = choices("office remote on_call training annual_leave sick_leave public_holiday comp_off off")


@pghistory.track()
class LeaveRequest(Versioned):
    engineer = models.ForeignKey("org.Engineer", on_delete=models.CASCADE)
    leave_type = models.CharField(
        max_length=10, choices=choices("annual sick casual comp_off training other")
    )
    start_date = models.DateField()
    end_date = models.DateField()
    working_days = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=10, choices=choices("requested approved rejected cancelled"), default="requested"
    )
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_comment = models.TextField(max_length=400, blank=True)
    approval_state = models.CharField(
        max_length=8, choices=choices("pending expired decided"), default="pending"
    )
    approval_expires_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    objects = PersonalQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=F("start_date")), name="leave_dates_ordered")
        ]
        indexes = [
            models.Index(fields=["engineer", "status", "start_date"]),
            models.Index(fields=["status", "approval_state"]),
        ]


@pghistory.track()
class ScheduleDay(Versioned):
    engineer = models.ForeignKey("org.Engineer", on_delete=models.CASCADE)
    date = models.DateField(db_index=True)
    shift = models.ForeignKey("org.ShiftTemplate", null=True, blank=True, on_delete=models.PROTECT)
    start_at = models.DateTimeField(null=True, blank=True)
    end_at = models.DateTimeField(null=True, blank=True)
    planned_hours = hours_field(default=8)
    availability = models.CharField(max_length=16, choices=AVAILABILITY)
    is_working = models.BooleanField(default=True)
    source = models.CharField(
        max_length=20,
        choices=choices("manual leave_approval holiday_calendar bulk_import external_sync"),
        default="manual",
    )
    leave_request = models.ForeignKey(LeaveRequest, null=True, blank=True, on_delete=models.SET_NULL)
    notes = models.TextField(max_length=400, blank=True)
    objects = PersonalQuerySet.as_manager()

    def clean(self):
        self.is_working, self.planned_hours = schedule_state(self.availability, self.planned_hours)
        if self.start_at and self.end_at and self.end_at <= self.start_at:
            raise ValidationError(
                {"end_at": "End must be after start, including the date for overnight shifts."}
            )

    def save(self, *args, **kwargs):
        self.clean()
        fields = kwargs.get("update_fields")
        if fields is not None and set(fields) & {"availability", "planned_hours", "is_working"}:
            kwargs["update_fields"] = set(fields) | {"is_working", "planned_hours"}
        super().save(*args, **kwargs)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["engineer", "date"], name="schedule_engineer_date_unique"),
            models.CheckConstraint(
                condition=(
                    Q(availability__in=WORKING, is_working=True)
                    | Q(
                        availability__in=PRIVATE + ("public_holiday", "off"),
                        is_working=False,
                        planned_hours=0,
                    )
                ),
                name="schedule_working_consistent",
            ),
        ]
