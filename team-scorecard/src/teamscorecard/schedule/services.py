from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from teamscorecard.accounts.policy import can, managed_teams, require
from teamscorecard.core.defaults import setting
from teamscorecard.daylog.services import check_version
from teamscorecard.org.models import Engineer
from teamscorecard.rules.calendar import instant_offset, planned_hours, team_today
from teamscorecard.rules.operations import default_schedule, planner_window
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.validation import validate_text
from teamscorecard.rules.workforce import (
    leave_availability,
    leave_range_allowed,
    leave_request_window,
    leave_working_days,
)

from .models import LeaveRequest, ScheduleDay


@transaction.atomic
def fill_week(user, team, anchor):
    require(user, "reviewer")
    if not managed_teams(user).filter(pk=team.pk).exists():
        raise PermissionDenied("Choose a team you manage.")
    people = list(
        Engineer.objects.visible_to(user)
        .filter(team=team, is_active=True, left_on__isnull=True)
        .select_related("team", "default_shift")
        .select_for_update(of=("self",))
        .order_by("pk")
    )
    if not people:
        raise ValidationError("This team has no active engineers in your scope.")
    for engineer in people:
        require(user, "write", engineer)
    today = team_today(Repository.team_fact(team), timezone.now())
    window = planner_window(Repository.team_fact(team), anchor, "week", today)
    repo = Repository(people, window["days"][0], window["days"][-1], schedule_only=True)
    created = 0
    for engineer in people:
        fact = repo.engineers[str(engineer.pk)]
        for day in window["days"]:
            _, new = ScheduleDay.objects.get_or_create(
                engineer=engineer,
                date=day,
                defaults={
                    **default_schedule(fact, day, engineer.work_mode),
                    "shift": engineer.default_shift,
                    "updated_by": user,
                },
            )
            created += new
    return {"created": created, "preserved": len(people) * len(window["days"]) - created}


@transaction.atomic
def save_schedule(user, engineer, day, expected_version, values, confirm_leave_override=False):
    require(user, "reviewer")
    require(user, "write", engineer)
    Engineer.objects.select_for_update().get(pk=engineer.pk)
    row = ScheduleDay.objects.select_for_update().filter(engineer=engineer, date=day).first()
    if row:
        check_version(row, expected_version)
        if row.leave_request_id and not confirm_leave_override:
            raise ValidationError("This day came from approved leave. Confirm the override before saving.")
    elif expected_version:
        raise ValidationError("The schedule changed; reload.")
    else:
        row = ScheduleDay(engineer=engineer, date=day)
    errors = validate_text(values.get("notes", ""), 400)
    if errors:
        raise ValidationError(list(errors))
    for field in ("availability", "shift", "planned_hours", "start_at", "end_at", "notes"):
        if field in values:
            setattr(row, field, values[field])
    row.source, row.updated_by = "manual", user
    row.version += 1
    row.full_clean()
    row.save()
    return row


@transaction.atomic
def request_leave(user, engineer, kind, start, end):
    if engineer.user_id != user.pk:
        raise PermissionDenied("Create requests only for your own profile.")
    Engineer.objects.select_for_update().get(pk=engineer.pk)
    if not leave_range_allowed(start, end, setting("LEAVE_AHEAD_DAYS")):
        raise ValidationError("Choose a valid date range.")
    repo = Repository([engineer], start, end)
    fact = repo.engineers[str(engineer.pk)]
    today = team_today(fact.team, timezone.now())
    if not leave_request_window(kind, start, end, today, setting("LEAVE_AHEAD_DAYS")):
        raise ValidationError("These dates are outside the leave request window.")
    if LeaveRequest.objects.filter(
        engineer=engineer, status__in=["requested", "approved"], start_date__lte=end, end_date__gte=start
    ).exists():
        raise ValidationError("This request overlaps an existing pending or approved request.")
    working = leave_working_days(fact, start, end, {d: r for (e, d), r in repo.schedules.items()})
    if not working:
        raise ValidationError("Select at least one working day.")
    approver = next(
        (
            candidate
            for candidate in (engineer.team.manager, engineer.team.technical_advisor)
            if candidate and can(candidate, "decide", engineer)
        ),
        None,
    )
    row = LeaveRequest(
        engineer=engineer,
        leave_type=kind,
        start_date=start,
        end_date=end,
        working_days=len(working),
        approver=approver,
        approval_expires_at=instant_offset(timezone.now(), setting("APPROVAL_EXPIRY_DAYS")),
        created_by=user,
        updated_by=user,
    )
    row.full_clean()
    row.save()
    from teamscorecard.jobs.tasks import leave_approval

    transaction.on_commit(lambda: leave_approval.defer(leave_id=str(row.pk)))
    return row


@transaction.atomic
def decide_leave(user, request_id, decision, expected_version, comment=""):
    initial = LeaveRequest.objects.visible_to(user).select_related("engineer").get(pk=request_id)
    Engineer.objects.select_for_update().get(pk=initial.engineer_id)
    row = LeaveRequest.objects.select_for_update().select_related("engineer__team").get(pk=request_id)
    check_version(row, expected_version)
    own_cancel = decision == "cancel" and row.status == "requested" and row.engineer.user_id == user.pk
    if not own_cancel:
        require(user, "decide", row)
    errors = validate_text(comment, 400)
    if errors:
        raise ValidationError(list(errors))
    if decision in {"reject", "cancel"} and not own_cancel and not comment.strip():
        raise ValidationError("Add a decision comment.")
    if row.status != "requested" and not (decision == "cancel" and row.status == "approved"):
        raise ValidationError("This leave request has already been decided.")
    warnings = []
    if decision == "approve":
        repo = Repository([row.engineer], row.start_date, row.end_date)
        fact = repo.engineers[str(row.engineer_id)]
        working = leave_working_days(
            fact, row.start_date, row.end_date, {d: r for (e, d), r in repo.schedules.items()}
        )
        availability = leave_availability(row.leave_type)
        for day in working:
            existing = ScheduleDay.objects.select_for_update().filter(engineer=row.engineer, date=day).first()
            defaults = {
                "availability": availability,
                "planned_hours": planned_hours(fact, day, repo.schedules.get((str(row.engineer_id), day)))
                if availability == "training"
                else 0,
                "source": "leave_approval",
                "leave_request": row,
                "updated_by": user,
                "version": existing.version + 1 if existing else 1,
            }
            ScheduleDay.objects.update_or_create(engineer=row.engineer, date=day, defaults=defaults)
        row.status = "approved"
        row.working_days = len(working)
    elif decision == "reject":
        row.status = "rejected"
    elif decision == "cancel":
        row.status = "cancelled"
        row.cancelled_at = timezone.now()
        linked = ScheduleDay.objects.filter(leave_request=row)
        if linked.exclude(source="leave_approval").exists():
            warnings.append("Some schedule days were edited by a reviewer and have been preserved.")
        linked.filter(source="leave_approval").delete()
    else:
        raise ValidationError("Choose approve, reject or cancel.")
    if not own_cancel:
        row.approver, row.decided_at, row.approval_state = user, timezone.now(), "decided"
    row.decision_comment, row.updated_by = comment, user
    row.version += 1
    row.save()
    from teamscorecard.notify.services import notify

    transaction.on_commit(
        lambda: notify(
            row.engineer.user,
            "N5",
            f"Leave {row.status}",
            f"{row.get_leave_type_display()}, {row.start_date} - {row.end_date}. "
            + (f"Comment: {comment}" if comment else "View your schedule for details."),
            "/my/leave",
            row.engineer,
            "email",
        )
    )
    return row, warnings
