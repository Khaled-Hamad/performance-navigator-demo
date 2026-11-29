import pghistory
from django.conf import settings
from django.core.validators import RegexValidator, URLValidator
from django.db import models

from teamscorecard.core.models import Record, Versioned
from teamscorecard.org.models import EVIDENCE, LEVEL, PersonalQuerySet, choices


@pghistory.track()
class Certification(Record):
    engineer = models.ForeignKey("org.Engineer", on_delete=models.CASCADE)
    exam_code = models.CharField(max_length=30)
    title = models.CharField(max_length=200)
    tier = models.CharField(max_length=14, choices=choices("fundamentals associate expert specialty other"))
    track = models.ForeignKey("org.CertTrack", on_delete=models.PROTECT)
    status = models.CharField(
        max_length=12, choices=choices("planned in_progress earned expired"), default="planned"
    )
    earned_on = models.DateField(null=True, blank=True)
    renewal_due = models.DateField(null=True, blank=True)
    partner_skilling = models.BooleanField(default=False)
    exam_retiring = models.BooleanField(default=False)
    credential_url = models.URLField(blank=True, validators=[URLValidator(schemes=["https"])])
    objects = PersonalQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["engineer", "exam_code"], name="cert_engineer_exam_unique")
        ]


@pghistory.track()
class PromotionEvidence(Versioned):
    engineer = models.ForeignKey("org.Engineer", on_delete=models.CASCADE)
    requirement = models.ForeignKey("org.LadderRequirement", null=True, blank=True, on_delete=models.PROTECT)
    target_level = models.CharField(max_length=2, choices=LEVEL)
    evidence_type = models.CharField(max_length=20, choices=EVIDENCE)
    status = models.CharField(
        max_length=14,
        choices=choices("planned in_progress submitted accepted not_accepted"),
        default="planned",
    )
    cycle = models.CharField(max_length=7, validators=[RegexValidator(r"^\d{4}-H[12]$")])
    description = models.TextField(max_length=2000)
    link = models.URLField(blank=True, validators=[URLValidator(schemes=["https"])])
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_on = models.DateField(null=True, blank=True)
    objects = PersonalQuerySet.as_manager()
