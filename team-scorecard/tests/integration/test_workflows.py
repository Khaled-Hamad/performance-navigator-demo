from datetime import date
from decimal import Decimal

import pytest
import time_machine
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from teamscorecard.daylog.models import TimeEntry
from teamscorecard.daylog.services import StaleRecord, review_day, save_day
from teamscorecard.schedule.models import ScheduleDay
from teamscorecard.schedule.services import decide_leave, request_leave
from teamscorecard.skills.models import SkillRating
from teamscorecard.skills.services import save_rating

pytestmark = pytest.mark.django_db
TODAY = date(2026, 10, 29)


def entries(actors, hours="8", case="2610290040005678"):
    return [{"category_id": str(actors["category"].pk), "hours": hours, "case_number": case}]


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_log_draft_submit_return_resubmit_approve(actors):
    user, engineer = actors["engineer"], actors["employee"]
    row, warnings = save_day(
        user, engineer, TODAY, 0, {"cases_resolved": 2, "fcr_cases": 1}, entries(actors, case="")
    )
    assert warnings and row.status == "draft"
    with pytest.raises(ValidationError):
        save_day(user, engineer, TODAY, row.version, {}, entries(actors, case=""), submit=True)
    row, _ = save_day(user, engineer, TODAY, row.version, {}, entries(actors), submit=True)
    with pytest.raises(PermissionDenied):
        review_day(user, row.pk, "approve", row.version)
    with pytest.raises(ValidationError):
        review_day(actors["manager"], row.pk, "return", row.version)
    row = review_day(actors["manager"], row.pk, "return", row.version, "Please review the case split.")
    row, _ = save_day(user, engineer, TODAY, row.version, {}, entries(actors), submit=True)
    with pytest.raises(StaleRecord):
        save_day(user, engineer, TODAY, 0, {}, entries(actors))
    row = review_day(actors["manager"], row.pk, "approve", row.version)
    assert row.status == "approved"
    assert row.entries.get().entry_no.startswith("TE-")
    with pytest.raises(PermissionDenied):
        save_day(user, engineer, TODAY, row.version, {}, entries(actors))
    assert (
        review_day(actors["manager"], row.pk, "reopen", row.version, "Correct category.").status == "returned"
    )


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_personal_data_and_database_integrity(actors):
    with pytest.raises(ValidationError):
        save_day(
            actors["engineer"],
            actors["employee"],
            TODAY,
            0,
            {},
            entries(actors),
            highlights="Customer test@example.com",
        )
    with pytest.raises(ValidationError):
        save_day(
            actors["engineer"],
            actors["employee"],
            TODAY,
            0,
            {"cases_resolved": 1, "fcr_cases": 2},
            entries(actors),
        )
    row, _ = save_day(actors["engineer"], actors["employee"], TODAY, 0, {}, entries(actors, hours="7.125"))
    assert row.total_hours == Decimal("7.25")
    with pytest.raises(IntegrityError), transaction.atomic():
        TimeEntry.objects.create(
            daily_log=row, engineer=actors["outsider"], entry_date=TODAY, category=actors["category"], hours=1
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        TimeEntry.objects.filter(daily_log=row).update(hours=Decimal("1.11"))


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_leave_decisions_and_manual_preservation(actors):
    row = request_leave(
        actors["engineer"], actors["employee"], "annual", date(2026, 11, 1), date(2026, 11, 3)
    )
    assert row.working_days == 3 and row.approver == actors["manager"]
    with pytest.raises(PermissionDenied):
        decide_leave(actors["engineer"], row.pk, "approve", row.version)
    row, _ = decide_leave(actors["manager"], row.pk, "approve", row.version)
    assert ScheduleDay.objects.filter(leave_request=row, availability="annual_leave").count() == 3
    day = ScheduleDay.objects.filter(leave_request=row).first()
    day.source = "manual"
    day.save()
    _, warnings = decide_leave(actors["manager"], row.pk, "cancel", row.version, "Cancelled by agreement.")
    assert warnings and ScheduleDay.objects.filter(leave_request=row).count() == 1


def test_skill_field_and_self_validation_boundaries(actors):
    from teamscorecard.org.models import Skill, SkillArea

    skill = Skill.objects.create(name="Test skill", area=SkillArea.objects.create(name="Test area"))
    row = SkillRating.objects.create(engineer=actors["employee"], skill=skill)
    with pytest.raises(ValidationError):
        save_rating(actors["engineer"], row.pk, row.version, {"validated_level": 4})
    with pytest.raises(PermissionDenied):
        save_rating(actors["engineer"], row.pk, row.version, {"validated_level": 4}, validate=True)
    row = save_rating(actors["engineer"], row.pk, row.version, {"self_level": 2})
    row = save_rating(actors["manager"], row.pk, row.version, {"validated_level": 3}, validate=True)
    assert row.self_level == 2 and row.validated_level == 3
