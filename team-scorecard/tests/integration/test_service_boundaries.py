from datetime import date, timedelta

import pytest
import time_machine
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from teamscorecard.daylog.models import DailyLog
from teamscorecard.daylog.services import StaleRecord, normalize_entries, review_day, save_day
from teamscorecard.notify.models import Notification
from teamscorecard.org.models import Skill, SkillArea
from teamscorecard.schedule.models import ScheduleDay
from teamscorecard.schedule.services import decide_leave, request_leave, save_schedule
from teamscorecard.skills.services import save_rating, validate_cell
from tests.http import response_body

from .test_workflows import entries

pytestmark = pytest.mark.django_db
TODAY = date(2026, 10, 29)


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_empty_scheduled_draft_has_editable_initial_category_rows(actors, signed_client):
    log = DailyLog.objects.create(engineer=actors["employee"], log_date=TODAY, planned_hours=8)
    response = signed_client(actors["engineer"]).get(f"/my/log?date={TODAY}", secure=True)
    assert response.status_code == 200
    assert response.context["formset"].total_form_count() == 1
    assert response.context["formset"].forms[0].initial["category"] == actors["category"].pk
    assert not log.entries.exists()
    log.status = "approved"
    log.save()
    response = signed_client(actors["engineer"]).get(f"/my/log?date={TODAY}", secure=True)
    assert response.context["read_only"] and response.context["formset"].total_form_count() == 0


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_log_invalid_dates_counters_entry_categories_and_review_states(actors):
    user, engineer, reviewer = actors["engineer"], actors["employee"], actors["manager"]
    for bad in ([{}] * 101, [{"category_id": "missing", "hours": 1}]):
        with pytest.raises(ValidationError):
            normalize_entries(bad)
    assert normalize_entries(entries(actors, hours="0")) == []
    with pytest.raises(StaleRecord):
        save_day(user, engineer, TODAY, 5, {}, entries(actors))
    for bad in (-1, 100001, "1"):
        with pytest.raises(ValidationError):
            save_day(user, engineer, TODAY, 0, {"cases_resolved": bad}, entries(actors))
    with pytest.raises(PermissionDenied):
        save_day(reviewer, engineer, TODAY - timedelta(days=91), 0, {}, entries(actors))
    row, _ = save_day(user, engineer, TODAY, 0, {}, entries(actors))
    with pytest.raises(ValidationError):
        review_day(reviewer, row.pk, "unknown", row.version)
    with pytest.raises(ValidationError, match="submitted"):
        review_day(reviewer, row.pk, "approve", row.version)
    with pytest.raises(ValidationError, match="expected state"):
        review_day(reviewer, row.pk, "return", row.version, "Please correct.")
    with pytest.raises(ValidationError):
        review_day(reviewer, row.pk, "return", row.version, "private@example.com")
    row, _ = save_day(reviewer, engineer, TODAY, row.version, {}, entries(actors), submit=True)
    assert row.reviewed_by == reviewer
    row = review_day(reviewer, row.pk, "approve", row.version)
    with pytest.raises(PermissionDenied):
        save_day(reviewer, engineer, TODAY, row.version, {}, entries(actors))
    DailyLog.objects.filter(pk=row.pk).update(log_date=TODAY - timedelta(days=100))
    with pytest.raises(PermissionDenied):
        review_day(reviewer, row.pk, "reopen", row.version, "Correction.")
    future = DailyLog.objects.create(
        engineer=engineer, log_date=TODAY + timedelta(days=1), status="submitted", planned_hours=8
    )
    with pytest.raises(PermissionDenied):
        review_day(reviewer, future.pk, "approve", future.version)
    future.refresh_from_db()
    assert future.status == "submitted" and future.reviewed_by is None


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_leave_window_overlap_cancel_and_schedule_override_guards(actors):
    user, engineer, reviewer = actors["engineer"], actors["employee"], actors["manager"]
    with pytest.raises(PermissionDenied):
        request_leave(reviewer, engineer, "annual", TODAY, TODAY)
    for start, end in (
        (TODAY + timedelta(days=1), TODAY),
        (TODAY, TODAY + timedelta(days=366)),
        (TODAY + timedelta(days=365), TODAY + timedelta(days=366)),
        (TODAY - timedelta(days=1), TODAY),
        (date(2026, 10, 30), date(2026, 10, 30)),
    ):
        with pytest.raises(ValidationError):
            request_leave(user, engineer, "annual", start, end)
    row = request_leave(user, engineer, "training", date(2026, 11, 1), date(2026, 11, 1))
    with pytest.raises(ValidationError, match="overlap"):
        request_leave(user, engineer, "annual", row.start_date, row.end_date)
    with pytest.raises(ValidationError):
        decide_leave(reviewer, row.pk, "reject", row.version)
    with pytest.raises(ValidationError):
        decide_leave(reviewer, row.pk, "reject", row.version, "private@example.com")
    with pytest.raises(ValidationError):
        decide_leave(reviewer, row.pk, "invalid", row.version)
    row, _ = decide_leave(reviewer, row.pk, "approve", row.version)
    day = ScheduleDay.objects.get(leave_request=row)
    assert day.is_working and day.planned_hours == 8
    with pytest.raises(ValidationError):
        save_schedule(reviewer, engineer, day.date, day.version, {"availability": "remote"})
    updated = save_schedule(reviewer, engineer, day.date, day.version, {"availability": "remote"}, True)
    assert updated.source == "manual" and updated.is_working
    with pytest.raises(ValidationError):
        decide_leave(reviewer, row.pk, "approve", row.version)
    own = request_leave(user, engineer, "annual", date(2026, 11, 2), date(2026, 11, 2))
    assert decide_leave(user, own.pk, "cancel", own.version)[0].status == "cancelled"
    rejected = request_leave(user, engineer, "annual", date(2026, 11, 3), date(2026, 11, 3))
    assert (
        decide_leave(reviewer, rejected.pk, "reject", rejected.version, "Please choose another day.")[
            0
        ].status
        == "rejected"
    )
    with pytest.raises(ValidationError):
        save_schedule(reviewer, engineer, TODAY, 2, {"availability": "office"})
    with pytest.raises(ValidationError):
        save_schedule(
            reviewer, engineer, TODAY, 0, {"availability": "office", "notes": "private@example.com"}
        )
    assert save_schedule(reviewer, engineer, TODAY, 0, {"availability": "office", "notes": ""}).is_working


def test_new_skill_cell_locking_filter_modes_and_validation_privacy(actors, signed_client):
    engineer, reviewer = actors["employee"], actors["manager"]
    area = SkillArea.objects.create(name="Fictional area")
    skill = Skill.objects.create(name="Fictional skill", area=area, is_critical=True)
    values = {"validated_level": 3, "target_level": 4, "evidence": "Fictional observed work"}
    with pytest.raises(PermissionDenied):
        validate_cell(engineer.user, engineer, skill, 0, values)
    with pytest.raises(ValidationError):
        validate_cell(reviewer, engineer, skill, 2, values)
    row = validate_cell(reviewer, engineer, skill, 0, values)
    assert row.validated_level == 3 and row.self_level is None
    with pytest.raises(StaleRecord):
        validate_cell(reviewer, engineer, skill, 0, values)
    with pytest.raises(ValidationError):
        save_rating(reviewer, row.pk, row.version, {"self_level": 4})
    with pytest.raises(ValidationError):
        save_rating(reviewer, row.pk, row.version, {"evidence": "private@example.com"}, validate=True)
    area.is_active = False
    area.save()
    with pytest.raises(ValidationError):
        validate_cell(reviewer, engineer, skill, row.version, values)
    area.is_active = True
    area.save()
    client = signed_client(reviewer)
    for mode in ("validated", "self", "gap", "pending"):
        response = client.get(
            "/skills/matrix",
            {
                "mode": mode,
                "team": actors["team"].pk,
                "area": area.pk,
                "critical": "1",
                "engineer": engineer.pk,
                "skill": skill.pk,
            },
            secure=True,
        )
        assert response.status_code == 200 and b"Fictional skill" in response_body(response)
    assert client.get("/skills/matrix", {"team": actors["other_team"].pk}, secure=True).status_code == 400
    assert client.get("/skills/matrix", {"mode": "invalid"}, secure=True).status_code == 400
    data = {"engineer": actors["peer_profile"].pk, "skill": skill.pk, "version": 0, **values}
    assert client.post("/skills/matrix", data, secure=True).status_code == 302
    assert client.post("/skills/matrix", data, secure=True).status_code == 409
    assert client.post("/skills/matrix", {}, secure=True).status_code == 400


def test_notification_centre_unread_before_recent_read_items(actors, signed_client):
    read = Notification.objects.create(
        user=actors["engineer"],
        title="Read fixture",
        body="Read",
        kind="Test",
        link="/my",
        read_at=timezone.now(),
    )
    unread = Notification.objects.create(
        user=actors["engineer"], title="Unread fixture", body="Unread", kind="Test", link="/my"
    )
    response = signed_client(actors["engineer"]).get("/notifications", secure=True)
    assert list(response.context["notifications"]) == [unread, read]
