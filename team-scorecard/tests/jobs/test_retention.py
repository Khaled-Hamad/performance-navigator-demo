from datetime import date, timedelta

import pytest
import time_machine
from django.apps import apps
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from teamscorecard.jobs.models import JobRun, JobSetting
from teamscorecard.jobs.tasks import housekeeping, leave_approval
from teamscorecard.org.models import Engineer
from teamscorecard.schedule.models import LeaveRequest
from teamscorecard.schedule.services import save_schedule

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_housekeeping_default_off_and_anonymises_old_leavers(actors):
    assert housekeeping(timestamp=0)["skipped"] == 1
    person = actors["outsider"]
    original_user = person.user
    person.start_date, person.left_on, person.is_active = date(2010, 1, 1), date(2020, 1, 1), False
    person.save()
    JobSetting.objects.create(job_code="housekeeping", enabled=True, params={"time": "02:00"})
    result = housekeeping(timestamp=0)
    person.refresh_from_db()
    original_user.refresh_from_db()
    assert result["anonymised_leavers"] == 1 and person.full_name.startswith("Former engineer #")
    assert person.email is None and person.user_id is None and not original_user.is_active
    assert original_user.email.endswith("@former.invalid") and not original_user.has_usable_password()
    assert not apps.get_model("org", "EngineerEvent").objects.filter(pgh_obj_id=person.pk).exists()
    assert Engineer.objects.filter(pk=person.pk).exists()
    assert JobRun.objects.get(job_code="housekeeping").status == "succeeded"


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_retention_erases_former_personal_records_and_old_versions_but_keeps_current_data(actors):
    from teamscorecard.career.models import Certification, PromotionEvidence
    from teamscorecard.daylog.models import DailyLog, TimeEntry
    from teamscorecard.jobs.retention import purge
    from teamscorecard.org.models import CertTrack, Skill, SkillArea
    from teamscorecard.schedule.models import ScheduleDay
    from teamscorecard.scorecards.models import CoachingNote
    from teamscorecard.skills.models import SkillRating

    former = actors["outsider"]
    former.start_date, former.left_on, former.is_active = date(2010, 1, 1), date(2020, 1, 1), False
    former.save()
    actors["employee"].start_date = date(2020, 1, 1)
    actors["employee"].save()
    skill = Skill.objects.create(name="Retention fixture", area=SkillArea.objects.create(name="Retention"))
    historical = SkillRating.objects.create(
        engineer=former, skill=skill, evidence="Private legacy evidence", development_action="Legacy action"
    )
    live = SkillRating.objects.create(engineer=actors["employee"], skill=skill, evidence="Current evidence")
    history = apps.get_model("skills", "SkillRatingEvent")
    cutoff = timezone.now() - timedelta(days=1095)
    history.objects.filter(pgh_obj_id=live.pk).update(pgh_created_at=cutoff - timedelta(seconds=1))
    live.evidence = "Current retained evidence"
    live.save()
    CoachingNote.objects.create(
        engineer=former,
        author=actors["manager"],
        date=date(2019, 1, 1),
        title="Legacy private note",
        summary="Private former colleague details",
    )
    Certification.objects.create(
        engineer=former,
        exam_code="LEGACY",
        title="Legacy credential",
        track=CertTrack.objects.create(name="Retention"),
        tier="other",
        credential_url="https://example.com/private-former-credential",
    )
    PromotionEvidence.objects.create(
        engineer=former,
        target_level="l2",
        evidence_type="coaching",
        cycle="2020-H1",
        description="Legacy identifying text",
    )
    LeaveRequest.objects.create(
        engineer=former,
        leave_type="sick",
        start_date=date(2019, 1, 1),
        end_date=date(2019, 1, 1),
        decision_comment="Legacy private circumstances",
    )
    ScheduleDay.objects.create(
        engineer=former,
        date=date(2019, 1, 1),
        availability="sick_leave",
        notes="Legacy private circumstances",
    )
    old_log = DailyLog.objects.create(engineer=actors["employee"], log_date=cutoff.date() - timedelta(days=1))
    kept_log = DailyLog.objects.create(engineer=actors["employee"], log_date=cutoff.date())
    TimeEntry.objects.create(
        daily_log=old_log,
        engineer=old_log.engineer,
        entry_date=old_log.log_date,
        category=actors["category"],
        hours=1,
        case_number="2610290040005678",
    )
    purge()
    assert not SkillRating.objects.filter(pk=historical.pk).exists()
    assert not history.objects.filter(engineer_id=former.pk).exists()
    assert history.objects.filter(pgh_obj_id=live.pk).count() == 1
    assert SkillRating.objects.get(pk=live.pk).evidence == "Current retained evidence"
    assert not DailyLog.objects.filter(pk=old_log.pk).exists()
    assert DailyLog.objects.filter(pk=kept_log.pk).exists()
    assert not TimeEntry.objects.filter(daily_log_id=old_log.pk).exists()
    for name in (
        "career.CertificationEvent",
        "career.PromotionEvidenceEvent",
        "scorecards.CoachingNoteEvent",
        "schedule.ScheduleDayEvent",
        "schedule.LeaveRequestEvent",
    ):
        assert not apps.get_model(name).objects.filter(engineer_id=former.pk).exists()
    assert not Certification.objects.filter(engineer=former).exists()
    assert not CoachingNote.objects.filter(engineer=former).exists()
    assert not ScheduleDay.objects.filter(engineer=former).exists()
    assert purge()["anonymised_leavers"] == 0


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_f7_event_trace_and_manual_schedule_override_guard(actors):
    row = LeaveRequest.objects.create(
        engineer=actors["employee"],
        leave_type="annual",
        status="requested",
        start_date=date(2026, 11, 1),
        end_date=date(2026, 11, 1),
        working_days=1,
        approver=actors["manager"],
    )
    assert leave_approval(str(row.pk)) == {"reason": "F7 is disabled"}
    JobSetting.objects.create(job_code="F7", enabled=True, params={"time": "event"})
    run = JobRun.objects.get(job_code="F7")
    run.delete()
    assert leave_approval(str(row.pk))["queued"] == 1
    assert JobRun.objects.get(job_code="F7").status == "succeeded"
    from teamscorecard.schedule.models import ScheduleDay

    schedule = ScheduleDay.objects.create(
        engineer=actors["employee"],
        date=row.start_date,
        availability="annual_leave",
        planned_hours=0,
        source="leave_approval",
        leave_request=row,
    )
    with pytest.raises(ValidationError, match="Confirm"):
        save_schedule(
            actors["manager"],
            actors["employee"],
            row.start_date,
            schedule.version,
            {"availability": "office", "planned_hours": 8},
        )
    saved = save_schedule(
        actors["manager"],
        actors["employee"],
        row.start_date,
        schedule.version,
        {"availability": "office", "planned_hours": 8},
        True,
    )
    assert saved.source == "manual" and saved.is_working and saved.planned_hours == 8
    with pytest.raises(PermissionDenied):
        save_schedule(actors["engineer"], actors["employee"], row.start_date, saved.version, {})
