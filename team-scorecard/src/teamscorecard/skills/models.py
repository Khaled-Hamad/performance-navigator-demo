import pghistory
from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.models import Q

from teamscorecard.core.models import Versioned
from teamscorecard.org.models import PersonalQuerySet


@pghistory.track()
class SkillRating(Versioned):
    engineer = models.ForeignKey("org.Engineer", on_delete=models.CASCADE)
    skill = models.ForeignKey("org.Skill", on_delete=models.PROTECT)
    self_level = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(4)])
    validated_level = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MaxValueValidator(4)]
    )
    target_level = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(4)])
    wants_to_grow = models.BooleanField(default=False)
    assessed_on = models.DateField(null=True, blank=True)
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    validated_on = models.DateField(null=True, blank=True)
    evidence = models.TextField(max_length=400, blank=True)
    development_action = models.TextField(max_length=400, blank=True)
    objects = PersonalQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["engineer", "skill"], name="rating_engineer_skill_unique"),
            *[
                models.CheckConstraint(
                    condition=Q(**{f"{f}__isnull": True}) | Q(**{f"{f}__lte": 4}), name=f"rating_{f}_range"
                )
                for f in ["self_level", "validated_level", "target_level"]
            ],
        ]
