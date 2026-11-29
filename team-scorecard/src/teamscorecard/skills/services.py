from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from teamscorecard.accounts.policy import require
from teamscorecard.daylog.services import check_version
from teamscorecard.org.models import Engineer
from teamscorecard.rules.calendar import team_today
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.validation import validate_text

from .models import SkillRating


@transaction.atomic
def assess_cell(user, engineer, skill, expected_version, values):
    require(user, "write", engineer)
    if engineer.user_id != user.pk:
        raise ValidationError("Self-assessments can only be changed by the engineer.")
    if not skill.is_active or not skill.area.is_active:
        raise ValidationError("Choose an active skill and skill area.")
    Engineer.objects.select_for_update().get(pk=engineer.pk)
    row, created = SkillRating.objects.get_or_create(engineer=engineer, skill=skill)
    if created and expected_version != 0:
        raise ValidationError("This skill rating changed; reload.")
    return save_rating(user, row.pk, row.version if created else expected_version, values)


@transaction.atomic
def validate_cell(user, engineer, skill, expected_version, values):
    require(user, "validate", engineer)
    if not skill.is_active or not skill.area.is_active:
        raise ValidationError("Choose an active skill and skill area.")
    Engineer.objects.select_for_update().get(pk=engineer.pk)
    row, created = SkillRating.objects.get_or_create(engineer=engineer, skill=skill)
    if created and expected_version != 0:
        raise ValidationError("This skill rating changed; reload.")
    return save_rating(user, row.pk, row.version if created else expected_version, values, validate=True)


@transaction.atomic
def save_rating(user, rating_id, expected_version, values, validate=False):
    initial = get_object_or_404(SkillRating.objects.visible_to(user).only("engineer_id"), pk=rating_id)
    Engineer.objects.select_for_update().get(pk=initial.engineer_id)
    row = (
        SkillRating.objects.visible_to(user)
        .select_for_update(of=("self",))
        .select_related("engineer__team")
        .get(pk=rating_id)
    )
    require(user, "validate" if validate else "write", row)
    if not validate and row.engineer.user_id != user.pk:
        raise ValidationError("Self-assessments can only be changed by the engineer.")
    check_version(row, expected_version)
    allowed = (
        {"validated_level", "target_level", "evidence", "development_action"}
        if validate
        else {"self_level", "wants_to_grow"}
    )
    if set(values) - allowed:
        raise ValidationError("This form contains fields you cannot change.")
    for field, value in values.items():
        if isinstance(value, str) and validate_text(value, 400):
            raise ValidationError(list(validate_text(value, 400)))
        setattr(row, field, value)
    repo = Repository([row.engineer], timezone.now().date(), timezone.now().date())
    today = team_today(repo.engineers[str(row.engineer_id)].team, timezone.now())
    if validate:
        row.validated_by, row.validated_on = user, today
    else:
        row.assessed_on = today
    row.version += 1
    row.updated_by = user
    row.full_clean()
    row.save()
    return row
