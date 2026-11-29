from functools import wraps
from typing import TypedDict
from urllib.parse import urlencode
from zoneinfo import available_timezones

from django import forms
from django.contrib import messages
from django.core.exceptions import ImproperlyConfigured, PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import models, transaction
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from teamscorecard.accounts.models import SecurityEvent, User
from teamscorecard.accounts.policy import can, has_role, managed_teams, require
from teamscorecard.career.models import PromotionEvidence
from teamscorecard.core.defaults import setting
from teamscorecard.core.exports import csv_response
from teamscorecard.core.models import Record
from teamscorecard.daylog.models import DailyLog, TimeEntry
from teamscorecard.daylog.services import check_version, review_day, validate_log
from teamscorecard.jobs.models import JobRun
from teamscorecard.myday.forms import DecisionForm, PeriodForm
from teamscorecard.org.models import Engineer, Skill, SkillArea, SupportTeam
from teamscorecard.rules.analytics import category_hours
from teamscorecard.rules.calendar import (
    day_offset,
    is_team_working_day,
    schedule_label,
    schedule_window,
    team_today,
    within_schedule_horizon,
)
from teamscorecard.rules.display import metric
from teamscorecard.rules.engine import CORE, LEVEL
from teamscorecard.rules.operations import (
    LOG_VIEWS,
    PLANNER_VIEWS,
    dashboard_periods,
    default_schedule,
    health_period,
    log_window,
    planner_grid,
    planner_window,
    record_windows,
    today_roster,
)
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.validation import review_flags
from teamscorecard.rules.workforce import (
    coverage,
    day_roster,
    pending_validation,
    rating_matches,
    skill_analysis,
    skill_gap,
    staffing,
)
from teamscorecard.schedule.models import AVAILABILITY, PRIVATE, LeaveRequest, ScheduleDay
from teamscorecard.schedule.services import decide_leave, fill_week, save_schedule
from teamscorecard.scorecards.models import WeeklyScorecard
from teamscorecard.scorecards.services import snapshot
from teamscorecard.skills.models import SkillRating
from teamscorecard.skills.services import save_rating

from .resources import RESOURCES


class MatrixRating(TypedDict):
    row: SkillRating
    gap: int
    editable: bool
    pending: bool


class MatrixSkill(TypedDict):
    skill: Skill
    coverage: dict
    ratings: list[MatrixRating]


class CalendarStaff(TypedDict):
    team: SupportTeam
    cells: list[dict]


class ReviewFilters(forms.Form):
    team = forms.ModelChoiceField(queryset=SupportTeam.objects.none(), required=False)
    tab = forms.ChoiceField(choices=(("logs", "Daily logs"), ("leave", "Leave requests")), required=False)
    view = forms.ChoiceField(
        choices=(("all", "All"), ("needs", "Needs a look"), ("clean", "Clean")), required=False
    )

    def __init__(self, user, data):
        super().__init__(data)
        field = self.fields["team"]
        if not isinstance(field, forms.ModelChoiceField):
            raise TypeError("Review teams must be scoped choices.")
        field.queryset = managed_teams(user)


def console_access(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not (can(request.user, "reviewer") or has_role(request.user, "leadership_viewer")):
            raise PermissionDenied("This console is restricted to reviewers and leadership.")
        return view(request, *args, **kwargs)

    return wrapped


def personal_queryset(resource, user):
    model = resource.model
    if resource.reference:
        return model.objects.all()
    return model.objects.visible_to(user)


def scope_engineers(user, current=False):
    qs = Engineer.objects.visible_to(user).select_related("team", "job_role", "user", "default_shift")
    return qs.filter(is_active=True, left_on__isnull=True) if current else qs


def review_flag_options():
    return {
        "warn_hours": setting("WARN_DAY_HOURS"),
        "max_hours": setting("MAX_DAY_HOURS"),
        "case_pattern": setting("CASE_NUMBER_PATTERN"),
    }


def value_for(row, field, user):
    if field == "availability" and hasattr(row, "public_availability"):
        return row.public_availability
    value = getattr(row, field)
    if field in {
        "utilization_pct",
        "compliance_pct",
        "fcr_pct",
        "aht_hours",
        "mentorship_hours",
        "csat_pct",
        "quality_audit_pct",
    }:
        return metric(value, field)
    if field == "availability" and value in PRIVATE and not can(user, "read_reason", row):
        return "Away"
    return value


def can_edit_resource(user, slug, obj=None):
    if RESOURCES[slug].read_only:
        return False
    if slug == "engineers":
        return has_role(user, "ops_admin") or bool(
            obj and can(user, "reviewer") and can(user, "write", obj) and obj.user_id != user.pk
        )
    if slug == "certifications" and obj is None:
        return has_role(user, "ops_admin")
    if slug in {"settings", "jobs"} or RESOURCES[slug].reference:
        return has_role(user, "ops_admin")
    if has_role(user, "leadership_viewer") and not can(user, "reviewer"):
        return False
    if obj is not None:
        if slug in {"certifications", "evidence"}:
            return can(user, "write", obj)
        return can(user, "reviewer") and managed_teams(user).filter(pk=obj.engineer.team_id).exists()
    return can(user, "reviewer")


@console_access
@require_http_methods(["GET"])
def today(request):
    people = scope_engineers(request.user, True)
    teams = SupportTeam.objects.filter(engineer__in=people).distinct()

    class ScopeForm(forms.Form):
        team = forms.ModelChoiceField(queryset=teams, required=False, empty_label="All teams in your scope")

    form = ScopeForm(request.GET)
    if not form.is_valid():
        return render(request, "form.html", {"title": "Choose a team", "form": form}, status=400)
    selected = form.cleaned_data["team"]
    if selected:
        people = people.filter(team=selected)
    people = list(people)
    team_rows = {person.team_id: person.team for person in people}
    periods = dashboard_periods(
        tuple(Repository.team_fact(team, ()) for team in team_rows.values()), timezone.now()
    )
    scores = {}
    roster = today_roster((), {}, {}, {})
    if periods:
        repo = Repository(
            people,
            min(row["start"] for row in periods.values()),
            max(row["today"] for row in periods.values()),
            viewer=request.user,
        )
        for person in people:
            window = periods[str(person.team_id)]
            scores[person.pk] = repo.score(person.pk, window["start"], window["today"])
        roster = today_roster(
            tuple(repo.engineers.values()),
            {str(person.pk): repo.day_facts(person.pk) for person in people},
            repo.schedules,
            periods,
        )
    hours = [
        {
            "name": team.name,
            "hours": category_hours(
                tuple(scores[person.pk] for person in people if person.team_id == team.pk)
            ),
        }
        for team in team_rows.values()
    ]
    if request.GET.get("format") == "csv":
        table = request.GET.get("table", "hours")
        if table == "hours":
            return csv_response(
                request.user,
                "team-today-hours",
                ["Team", "Category", "Hours"],
                [[row["name"], name, value] for row in hours for name, value in row["hours"].items()],
            )
        if table == "availability":
            return csv_response(
                request.user,
                "team-today-availability",
                ["Availability", "Engineers"],
                [[row["name"], row["value"]] for row in roster["availability"]],
            )
        return HttpResponse("Choose a valid Team Today chart table.", status=400)
    logs = DailyLog.objects.visible_to(request.user).filter(engineer__in=people)
    leave = LeaveRequest.objects.visible_to(request.user).filter(engineer__in=people)
    awaiting = logs.filter(status="submitted").exclude(engineer__user=request.user)
    requested = leave.filter(status="requested").exclude(engineer__user=request.user)
    returned = logs.filter(status="returned")
    awaiting_count, leave_count = awaiting.count(), requested.count()
    health = {}
    if has_role(request.user, "ops_admin"):
        from teamscorecard.notify.models import ReminderLog

        window = health_period(timezone.now())
        health = {
            "failures": JobRun.objects.filter(status="failed", created_at__gte=window["since"]).count(),
            "sent": ReminderLog.objects.filter(date=window["today"], result="sent").count(),
            "failed": ReminderLog.objects.filter(date=window["today"], result="failed").count(),
        }
    return render(
        request,
        "console/today.html",
        {
            "title": "Team Today",
            "scope_form": form,
            "selected_team": selected,
            "category_colours": repo.category_colours if periods else {},
            "awaiting": awaiting_count,
            "returned": returned.count(),
            "leave_count": leave_count,
            "review_count": awaiting_count + leave_count if can(request.user, "reviewer") else 0,
            "awaiting_rows": awaiting.select_related("engineer").order_by("log_date")[:10],
            "returned_rows": returned.select_related("engineer").order_by("log_date")[:10],
            "leave_rows": requested.select_related("engineer").order_by("start_date")[:10],
            "roster": roster,
            "team_hours": hours,
            "engineers": people[:50],
            "health": health,
            "runs": JobRun.objects.order_by("-created_at")[:5] if has_role(request.user, "ops_admin") else [],
        },
    )


@console_access
@require_http_methods(["GET"])
def logs(request):
    view = request.GET.get("view") or request.GET.get("status") or "submitted"
    view = "drafts" if view == "draft" else view
    if view not in dict(LOG_VIEWS):
        return HttpResponse("Unknown log view.", status=400)
    people = scope_engineers(request.user)
    teams = SupportTeam.objects.filter(engineer__in=people).distinct()

    class LogFilters(forms.Form):
        view = forms.ChoiceField(choices=LOG_VIEWS, required=False)
        team = forms.ModelChoiceField(queryset=teams, required=False, empty_label="All teams in your scope")
        search = forms.CharField(max_length=100, required=False, label="Engineer")

    data = request.GET.copy()
    data["view"] = view
    form = LogFilters(data)
    if not form.is_valid():
        return render(request, "form.html", {"title": "Choose log filters", "form": form}, status=400)
    if form.cleaned_data["team"]:
        teams = teams.filter(pk=form.cleaned_data["team"].pk)
    rows = DailyLog.objects.visible_to(request.user).select_related("engineer")
    criteria = Q(pk__in=[])
    for team in teams:
        fact = Repository.team_fact(team, ())
        window = log_window(view, fact, team_today(fact, timezone.now()))
        clause = Q(engineer__team=team)
        if window.start is not None:
            clause &= Q(log_date__range=(window.start, window.end))
        if window.status:
            clause &= Q(status=window.status)
        if window.exceptions:
            clause &= Q(total_hours__gt=setting("WARN_DAY_HOURS")) | Q(productive_hours=0)
        criteria |= clause
    rows = rows.filter(criteria)
    if form.cleaned_data["search"]:
        rows = rows.filter(engineer__full_name__icontains=form.cleaned_data["search"])
    columns = {
        "engineer": "engineer__full_name",
        "date": "log_date",
        "status": "status",
        "hours": "total_hours",
        "resolved": "cases_resolved",
        "fcr": "fcr_cases",
        "backlog": "backlog",
    }
    sort = request.GET.get("sort", "-date")
    if sort.lstrip("-") not in columns:
        return HttpResponse("Unknown log sort column.", status=400)
    ordering = ("-" if sort.startswith("-") else "") + columns[sort.lstrip("-")]
    rows = rows.order_by(ordering, "pk")
    if request.GET.get("format") == "csv":
        return csv_response(
            request.user,
            "daily-logs",
            [
                "Engineer",
                "Date",
                "Status",
                "Hours",
                "Cases resolved",
                "Resolved on first contact",
                "Open backlog",
            ],
            (
                (
                    row.engineer.full_name,
                    row.log_date,
                    row.status,
                    row.total_hours,
                    row.cases_resolved,
                    row.fcr_cases,
                    row.backlog,
                )
                for row in rows.iterator(chunk_size=1000)
            ),
        )
    query = data.copy()
    query.pop("page", None)
    query.pop("format", None)
    return render(
        request,
        "console/logs.html",
        {
            "title": "Daily logs",
            "logs": Paginator(rows, 50).get_page(request.GET.get("page")),
            "filter_form": form,
            "query": query.urlencode(),
            "sort": sort,
            "headers": [
                {"key": key, "label": label, "next": "-" + key if sort == key else key}
                for key, label in (
                    ("engineer", "Engineer"),
                    ("date", "Day"),
                    ("status", "Status"),
                    ("hours", "Hours"),
                    ("resolved", "Cases resolved"),
                    ("fcr", "Resolved on first contact"),
                    ("backlog", "Open backlog"),
                )
            ],
        },
    )


@console_access
@require_http_methods(["GET", "POST"])
def log_record(request, pk):
    row = get_object_or_404(DailyLog.objects.visible_to(request.user).select_related("engineer"), pk=pk)
    if request.GET.get("record_tab", "record") not in {"record", "history"}:
        return HttpResponse("Unknown record tab.", status=400)
    if request.GET.get("record_tab") == "history":
        return record_history(request, "logs", row)
    if request.method == "POST":
        require(request.user, "approve", row)
    queue_filters = None
    if request.GET.get("queue") == "1":
        queue_filters = ReviewFilters(request.user, request.GET)
        if not queue_filters.is_valid():
            return render(
                request, "form.html", {"title": "Choose review filters", "form": queue_filters}, status=400
            )
    form = DecisionForm(
        request.POST or None,
        initial={
            "version": row.version,
            "action": "reopen" if row.status == "approved" else "approve",
        },
    )
    action_field = form.fields["action"]
    if not isinstance(action_field, forms.ChoiceField):
        raise TypeError("Review actions must use explicit choices.")
    action_field.choices = (
        [("reopen", "Reopen approved day")]
        if row.status == "approved"
        else [("approve", "Approve"), ("return", "Return for correction")]
    )
    if request.method == "POST" and form.is_valid():
        try:
            review_day(
                request.user,
                pk,
                form.cleaned_data["action"],
                form.cleaned_data["version"],
                form.cleaned_data["comment"],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Review saved.")
            if queue_filters:
                scope = managed_teams(request.user)
                team = queue_filters.cleaned_data["team"]
                if team:
                    scope = scope.filter(pk=team.pk)
                candidates = (
                    DailyLog.objects.visible_to(request.user)
                    .filter(engineer__team__in=scope, status="submitted")
                    .exclude(engineer__user=request.user)
                    .order_by("log_date", "pk")
                )
                mode = queue_filters.cleaned_data["view"] or "all"
                options = review_flag_options()
                following = next(
                    (
                        identity
                        for identity, fact in Repository.review_candidates(candidates)
                        if mode == "all" or bool(review_flags(fact, **options)) == (mode == "needs")
                    ),
                    None,
                )
                query = f"view={mode}" + (f"&team={team.pk}" if team else "")
                if following:
                    return redirect(f"/console/logs/{following}?queue=1&{query}")
                return redirect(f"/review?{query}")
            return redirect("/review")
    return render(
        request,
        "console/log_record.html",
        {
            "title": f"Daily log - {row.engineer.full_name}",
            "advance_review": bool(queue_filters),
            "log": row,
            "entries": row.entries.select_related("category"),
            "form": form,
            "editable": can(request.user, "approve", row),
            "history": row.events.order_by("-pgh_created_at")[:30],
            "queue_review": queue_filters is not None,
        },
    )


@console_access
@require_http_methods(["GET", "POST"])
def edit_log(request, pk):
    row = get_object_or_404(DailyLog.objects.visible_to(request.user).select_related("engineer__team"), pk=pk)
    require(request.user, "reviewer")
    require(request.user, "write", row)
    if row.engineer.user_id == request.user.pk:
        raise PermissionDenied("Use Log my day for your own log.")
    from teamscorecard.myday.views import day_editor

    return day_editor(request, row.engineer, day_override=row.log_date, return_url=f"/console/logs/{row.pk}")


@console_access
@require_http_methods(["GET", "POST"])
def review(request):
    require(request.user, "reviewer")
    filters = ReviewFilters(request.user, request.GET)
    if not filters.is_valid():
        return render(request, "form.html", {"title": "Choose review filters", "form": filters}, status=400)
    selected_team = filters.cleaned_data["team"]
    options = review_flag_options()
    teams = managed_teams(request.user)
    if selected_team:
        teams = teams.filter(pk=selected_team.pk)
    log_rows = (
        DailyLog.objects.visible_to(request.user)
        .filter(engineer__team__in=teams, status="submitted")
        .exclude(engineer__user=request.user)
        .select_related("engineer")
        .prefetch_related("entries__category")
        .order_by("log_date", "pk")
    )
    leave_rows = (
        LeaveRequest.objects.visible_to(request.user)
        .filter(engineer__team__in=teams, status="requested")
        .exclude(engineer__user=request.user)
        .select_related("engineer")
        .order_by("start_date", "pk")
    )
    if request.method == "POST":
        selected = request.POST.getlist("selected")
        action, comment = request.POST.get("action"), request.POST.get("comment", "")
        if (
            action not in {"approve_clean", "approve_selected", "return"}
            or not selected
            or len(selected) > 100
        ):
            return HttpResponse("Select up to 100 logs and a valid review action.", status=400)
        processed, skipped = 0, 0
        skipped_details = []
        try:
            import uuid

            parsed = []
            for token in selected:
                try:
                    identity, version = token.split(":")
                    parsed.append((uuid.UUID(identity), int(version)))
                except (ValueError, TypeError) as error:
                    raise ValidationError("Invalid selected log or version.") from error
            if len({identity for identity, _ in parsed}) != len(parsed):
                raise ValidationError("Select each log only once.")
            with transaction.atomic():
                locked = {
                    row.pk: row
                    for row in DailyLog.objects.visible_to(request.user)
                    .filter(pk__in=[identity for identity, _ in parsed])
                    .select_for_update(of=("self",))
                    .select_related("engineer")
                    .order_by("pk")
                }
                if len(locked) != len(parsed):
                    raise Http404("One or more selected logs are not accessible.")
                for identity, version in parsed:
                    log = locked[identity]
                    require(request.user, "approve" if action != "return" else "return", log)
                    try:
                        check_version(log, version)
                        if action == "approve_clean":
                            fact = Repository.review_fact(log)
                            validation = validate_log(log, list(fact.entries), True)
                            if review_flags(fact, **options) or validation.warnings:
                                raise ValidationError("Flagged log left for individual review.")
                        review_day(
                            request.user,
                            log.pk,
                            "approve" if action != "return" else "return",
                            version,
                            comment,
                        )
                    except ValidationError as error:
                        skipped += 1
                        skipped_details.append(
                            f"{log.engineer.full_name} - {log.log_date}: {'; '.join(error.messages)}"
                        )
                        continue
                    processed += 1
        except ValidationError as error:
            messages.error(request, "; ".join(error.messages))
        else:
            messages.success(
                request, f"Reviewed {processed} logs; left {skipped} flagged logs for individual review."
            )
            for detail in skipped_details:
                messages.warning(request, detail)
        return redirect("/review")
    view = filters.cleaned_data["view"] or "all"
    if view == "all":
        page = Paginator(log_rows, 50).get_page(request.GET.get("page"))
        displayed = list(page)
    else:
        identities = [
            pk
            for pk, fact in Repository.review_candidates(log_rows)
            if bool(review_flags(fact, **options)) == (view == "needs")
        ]
        page = Paginator(identities, 50).get_page(request.GET.get("page"))
        displayed = list(log_rows.filter(pk__in=page.object_list))
    query = request.GET.copy()
    query.pop("page", None)
    queue_rows = [
        {"log": log, "flags": review_flags(Repository.review_fact(log), **options)} for log in displayed
    ]
    return render(
        request,
        "console/review.html",
        {
            "title": "Review queue",
            "filters": filters,
            "tab": filters.cleaned_data["tab"] or "logs",
            "teams": managed_teams(request.user),
            "selected_team": selected_team,
            "log_count": log_rows.count(),
            "leave_count": leave_rows.count(),
            "page": page,
            "query": query.urlencode(),
            "queue_rows": queue_rows,
            "has_clean": any(not row["flags"] for row in queue_rows),
            "requests": Paginator(leave_rows, 50).get_page(request.GET.get("page")),
        },
    )


@console_access
@require_http_methods(["GET", "POST"])
def leave_record(request, pk):
    row = get_object_or_404(
        LeaveRequest.objects.visible_to(request.user)
        .select_related("engineer__team")
        .defer("leave_type", "decision_comment"),
        pk=pk,
    )
    if request.GET.get("record_tab", "record") not in {"record", "history"}:
        return HttpResponse("Unknown record tab.", status=400)
    if request.GET.get("record_tab") == "history":
        return record_history(request, "leave", row)
    if request.method == "POST":
        require(request.user, "decide", row)
    form = DecisionForm(
        request.POST if request.method == "POST" else None,
        initial={"version": row.version, "action": "cancel" if row.status == "approved" else "approve"},
    )
    action_field = form.fields["action"]
    if not isinstance(action_field, forms.ChoiceField):
        raise TypeError("Leave decisions must use explicit choices.")
    action_field.choices = (
        [("cancel", "Cancel approved leave")]
        if row.status == "approved"
        else [("approve", "Approve"), ("reject", "Reject request")]
        if row.status == "requested"
        else []
    )
    if request.method == "POST" and form.is_valid():
        try:
            _, warnings = decide_leave(
                request.user,
                pk,
                form.cleaned_data["action"],
                form.cleaned_data["version"],
                form.cleaned_data["comment"],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            for warning in warnings:
                messages.warning(request, warning)
            return redirect("/review")
    impacts = Repository.leave_impact(row)
    return render(
        request,
        "console/leave_record.html",
        {
            "title": "Leave request",
            "leave": row,
            "form": form,
            "impact": impacts,
            "reason": row.leave_type if can(request.user, "read_reason", row) else "Away",
            "decision_comment": row.decision_comment if can(request.user, "read_reason", row) else "",
            "editable": row.status in {"requested", "approved"} and can(request.user, "decide", row),
            "record_navigation": True,
        },
    )


@console_access
@require_http_methods(["GET"])
def leave_list(request):
    view = request.GET.get("view", "pending")
    people = scope_engineers(request.user)

    class LeaveFilters(forms.Form):
        team = forms.ModelChoiceField(
            queryset=SupportTeam.objects.filter(engineer__in=people).distinct(),
            required=False,
        )
        engineer = forms.ModelChoiceField(queryset=people, required=False)
        search = forms.CharField(max_length=100, required=False)
        sort = forms.ChoiceField(
            required=False,
            choices=[
                (field, label)
                for field, label in (
                    ("start_date", "Start date"),
                    ("-start_date", "Newest start date"),
                    ("end_date", "End date"),
                    ("engineer", "Engineer"),
                    ("-engineer", "Engineer descending"),
                    ("status", "Status"),
                    ("working_days", "Working days"),
                    ("type", "Leave type visible to you"),
                )
            ],
        )

    form = LeaveFilters(request.GET)
    if not form.is_valid():
        return render(request, "form.html", {"title": "Choose leave filters", "form": form}, status=400)
    if form.cleaned_data["team"]:
        people = people.filter(team=form.cleaned_data["team"])
    if form.cleaned_data["engineer"]:
        if not people.filter(pk=form.cleaned_data["engineer"].pk).exists():
            return HttpResponse("Choose an engineer in the selected team.", status=400)
        people = people.filter(pk=form.cleaned_data["engineer"].pk)
    rows = (
        LeaveRequest.objects.filter(engineer__in=people)
        .select_related("engineer")
        .defer(
            "leave_type",
            "decision_comment",
        )
        .annotate(visible_type=Repository.leave_reason(request.user))
    )
    window = record_windows(timezone.now())
    today = window["today"]
    if view == "pending":
        rows = rows.filter(status="requested")
    elif view == "upcoming":
        rows = rows.filter(status="approved", end_date__gte=today)
    elif view == "year":
        rows = rows.filter(start_date__gte=window["year_start"], start_date__lte=window["year_end"])
    else:
        return HttpResponse("Unknown leave view.", status=400)
    if form.cleaned_data["search"]:
        rows = rows.filter(
            Q(engineer__full_name__icontains=form.cleaned_data["search"])
            | Q(engineer__alias__icontains=form.cleaned_data["search"])
        )
    sort = form.cleaned_data["sort"] or "start_date"
    sort = {
        "engineer": "engineer__full_name",
        "-engineer": "-engineer__full_name",
        "type": "visible_type",
    }.get(sort, sort)
    rows = rows.order_by(sort, "pk")
    if request.GET.get("format") == "csv":
        return csv_response(
            request.user,
            "leave-requests",
            ["Engineer", "Type", "From", "To", "Working days", "Status"],
            (
                [
                    row.engineer.full_name,
                    row.visible_type,
                    row.start_date,
                    row.end_date,
                    row.working_days,
                    row.status,
                ]
                for row in rows.iterator(chunk_size=1000)
            ),
        )
    page = Paginator(rows, 50).get_page(request.GET.get("page"))
    return render(
        request,
        "console/leave_list.html",
        {
            "title": "Leave requests",
            "page": page,
            "filters": form,
            "rows": [(row, row.visible_type) for row in page],
        },
    )


@console_access
@require_http_methods(["GET", "POST"])
def schedule_cell(request):
    require(request.user, "reviewer")

    class CellForm(forms.Form):
        engineer = forms.ModelChoiceField(queryset=scope_engineers(request.user))
        date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    identity = CellForm(request.GET)
    if not identity.is_valid():
        return render(request, "form.html", {"title": "Choose a schedule cell", "form": identity}, status=400)
    engineer, day = identity.cleaned_data["engineer"], identity.cleaned_data["date"]
    if not within_schedule_horizon(day, timezone.now().date()):
        return HttpResponse("Choose a schedule within one year.", status=400)
    row = ScheduleDay.objects.filter(engineer=engineer, date=day).first()
    return_url = f"/console/calendar?team={engineer.team_id}&date={day}"
    if request.GET.get("origin") == "planner":
        try:
            back_team = forms.ModelChoiceField(queryset=managed_teams(request.user), required=False).clean(
                request.GET.get("team")
            )
            back_view = forms.ChoiceField(choices=PLANNER_VIEWS).clean(request.GET.get("view") or "week")
            back_anchor = forms.DateField(required=False).clean(request.GET.get("anchor")) or day
            fact = Repository.team_fact(back_team) if back_team else None
            planner_window(
                fact,
                back_anchor,
                back_view,
                team_today(fact, timezone.now()) if fact else timezone.now().date(),
            )
        except (ValidationError, ValueError):
            return HttpResponse("Choose valid planner return filters.", status=400)
        return_url = "/console/schedule?" + urlencode(
            {"team": back_team.pk if back_team else "", "date": back_anchor, "view": back_view}
        )
    elif request.GET.get("origin") == "calendar":
        try:
            back_team = forms.ModelChoiceField(
                queryset=SupportTeam.objects.filter(is_active=True),
                required=False,
            ).clean(request.GET.get("team"))
            back_anchor = forms.DateField(required=False).clean(request.GET.get("anchor")) or day
            fact = Repository.team_fact(back_team) if back_team else None
            visible_days = schedule_window(fact, back_anchor)["days"]
            if day not in visible_days or (back_team and engineer.team_id != back_team.pk):
                raise ValidationError("The cell must belong to the visible calendar.")
        except ValidationError:
            return HttpResponse("Choose valid calendar return filters.", status=400)
        return_url = "/console/calendar?" + urlencode(
            {"team": back_team.pk if back_team else "", "date": back_anchor, "day": day}
        )

    class ScheduleForm(forms.ModelForm):
        version_token = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
        confirm_leave_override = forms.BooleanField(
            required=False, label="I confirm overriding this approved leave day"
        )

        class Meta:
            model = ScheduleDay
            fields = ["availability", "shift", "planned_hours", "start_at", "end_at", "notes"]

    initial: dict[str, object] = {"version_token": row.version if row else 0}
    if row is None:
        defaults = default_schedule(Repository.engineer_fact(engineer), day, engineer.work_mode)
        initial.update(
            availability=defaults["availability"],
            planned_hours=defaults["planned_hours"],
            shift=engineer.default_shift_id,
        )
    form = ScheduleForm(request.POST or None, instance=row, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            save_schedule(
                request.user,
                engineer,
                day,
                form.cleaned_data["version_token"],
                form.cleaned_data,
                form.cleaned_data["confirm_leave_override"],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            return redirect(return_url)
    return render(
        request,
        "console/schedule_cell.html",
        {
            "title": f"Schedule - {engineer.full_name} - {day}",
            "form": form,
            "editable": True,
            "return_url": return_url,
            "schedule_row": row,
            "explanation": "Approved leave day: confirm before changing."
            if row and row.leave_request_id
            else "",
        },
    )


def record_history(request, slug, row):
    if request.method != "GET":
        raise PermissionDenied("Record history is read-only.")
    entry_log = None
    if slug == "logs" and request.GET.get("entry"):
        try:
            entry_id = forms.UUIDField().clean(request.GET["entry"])
        except ValidationError as error:
            return HttpResponse("; ".join(error.messages), status=400)
        entry_log = row
        row = TimeEntry(pk=entry_id, daily_log=entry_log, engineer=entry_log.engineer)
    excluded = {"id", "created_at", "updated_at", "version", "created_by", "updated_by"}
    if not has_role(request.user, "ops_admin"):
        excluded |= {"email", "user"}
    if not can(request.user, "read_reason", row):
        excluded |= {"leave_type", "decision_comment", "availability", "notes"}
    fields = [field for field in row._meta.fields if field.name not in excluded]
    events = getattr(row, "events", None)
    if entry_log is not None:
        if events is None:
            raise ImproperlyConfigured("Time-entry history requires its audit event stream.")
        events = events.filter(daily_log_id=entry_log.pk)
        if not events.exists():
            raise Http404("No retained entry history belongs to this day.")
    tracked = events is not None
    source = (
        events.only(
            "pgh_created_at",
            "pgh_label",
            "version",
            "updated_by",
            "pgh_context",
            *[field.name for field in fields],
        )
        .select_related("updated_by", "pgh_context")
        .order_by("-pgh_created_at", "-pgh_id")
        if events is not None
        else SecurityEvent.objects.filter(
            event="record_changed",
            detail__resource=slug,
            detail__id=str(row.pk),
        ).order_by("-created_at", "-pk")
    )
    page = Paginator(source, 50).get_page(request.GET.get("page"))
    entries = []
    if events is not None:
        versions = list(source[page.start_index() - 1 : page.end_index() + 1]) if page.paginator.count else []
        for index, item in enumerate(versions[:50]):
            previous = versions[index + 1] if index + 1 < len(versions) else None
            changes = []
            for field in fields:
                before = field.value_from_object(previous) if previous else None
                after = field.value_from_object(item)
                if before != after:
                    choices = dict(field.flatchoices)
                    if isinstance(field, models.DecimalField) and (
                        field.name.endswith("_hours") or field.name == "hours"
                    ):
                        before, after = metric(before, "hours"), metric(after, "hours")
                    elif isinstance(field, models.DecimalField) and field.name.endswith("_pct"):
                        before, after = metric(before, field.name), metric(after, field.name)
                    elif choices:
                        before, after = choices.get(before, before), choices.get(after, after)
                    changes.append(
                        (
                            field.name,
                            before,
                            after,
                        )
                    )
            entries.append(
                {
                    "at": item.pgh_created_at,
                    "event": item.pgh_label,
                    "version": item.version,
                    "actor": (item.pgh_context.metadata.get("user") if item.pgh_context else None)
                    or item.updated_by,
                    "changes": changes,
                }
            )
    else:
        entries = [
            {
                "at": item.created_at,
                "event": item.detail.get("action", "record_changed"),
                "version": None,
                "actor": item.user,
                "changes": [],
            }
            for item in page
        ]
    return render(
        request,
        "console/history.html",
        {
            "title": "Record history",
            "entries": entries,
            "page": page,
            "tracked": tracked,
            "record_navigation": True,
        },
    )


def resource_views(request, slug, qs):
    fields = {field.name: field for field in qs.model._meta.fields}
    presets = {
        "scorecards": (("last_week", "Last week"), ("watch", "Watch or needs support - last 8 weeks")),
        "quality-scores": (("active", "Active"), ("six_months", "Last 6 months")),
        "coaching": (("mine", "My coaching notes"), ("follow_up", "Follow-ups in the next 14 days")),
        "holidays": (("upcoming", "Upcoming"), ("all", "All")),
        "reminders": (("last_seven", "Last 7 days"), ("all", "All")),
        "skill-ratings": (
            ("pending", "Pending validation"),
            ("gaps", "Gaps vs target"),
            ("critical", "Critical skills at level 2 or below"),
            ("all", "All skill ratings"),
        ),
    }
    if slug not in presets:
        presets[slug] = (("all", "All records"),)
        if "is_active" in fields or "engineer" in fields:
            presets[slug] += (("active", "Active"), ("inactive", "Inactive or departed"))

    class Filters(forms.Form):
        view = forms.ChoiceField(choices=presets[slug], required=False, label="View")
        search = forms.CharField(max_length=100, required=False)

    if "engineer" in fields or slug == "engineers":
        Filters.base_fields["team"] = forms.ModelChoiceField(
            queryset=SupportTeam.objects.filter(pk__in=scope_engineers(request.user).values("team_id")),
            required=False,
        )
        Filters.base_fields["engineer"] = forms.ModelChoiceField(
            queryset=scope_engineers(request.user),
            required=False,
        )
    for name in (
        "office",
        "group",
        "kpi",
        "scope",
        "level",
        "evidence_type",
        "work_mode",
        "status",
        "career_level",
        "tier",
    ):
        field = fields.get(name)
        if field is not None and (field.choices or name == "office"):
            Filters.base_fields[name] = forms.ChoiceField(
                choices=[
                    ("", "All"),
                    *(
                        field.choices
                        or [
                            (value, value)
                            for value in qs.exclude(**{name: ""})
                            .order_by(name)
                            .values_list(name, flat=True)
                            .distinct()
                        ]
                    ),
                ],
                required=False,
            )
    for name in ("job_role", "default_shift", "primary_queue", "area", "track", "skill", "requirement"):
        field = fields.get(name)
        if isinstance(field, models.ForeignKey):
            related_model = field.related_model
            if not isinstance(related_model, type):
                raise ImproperlyConfigured(f"Unresolved list-filter relation: {name}.")
            Filters.base_fields[name] = forms.ModelChoiceField(
                queryset=related_model._default_manager.filter(pk__in=qs.values(name)),
                required=False,
            )
    if slug == "reminders":
        for field in ("reminder_type", "channel", "result"):
            Filters.base_fields[field] = forms.ChoiceField(
                choices=[
                    ("", "All"),
                    *[
                        (value, value.replace("_", " ").title())
                        for value in qs.order_by(field).values_list(field, flat=True).distinct()
                    ],
                ],
                required=False,
            )
    data = request.GET.copy()
    data["view"] = data.get("view") or presets[slug][0][0]
    form = Filters(data)
    if not form.is_valid():
        raise ValidationError("Choose valid scoped record filters.")
    view = form.cleaned_data["view"] or presets[slug][0][0]
    for name, value in form.cleaned_data.items():
        if name in {"view", "search", "reminder_type", "channel", "result"} or not value:
            continue
        lookup = name
        if name == "team" and "engineer" in fields:
            if "team" in fields:
                qs = qs.filter(Q(team=value) | Q(engineer__team=value))
                continue
            lookup = "engineer__team"
        elif name == "engineer" and slug == "engineers":
            lookup = "pk"
        qs = qs.filter(**{lookup: value})
    if slug not in {
        "scorecards",
        "quality-scores",
        "coaching",
        "holidays",
        "reminders",
        "skill-ratings",
    } and view in {"active", "inactive"}:
        active = (
            Q(is_active=True)
            if "is_active" in fields
            else Q(engineer__is_active=True, engineer__left_on__isnull=True)
        )
        if "left_on" in fields:
            active &= Q(left_on__isnull=True)
        qs = qs.filter(active if view == "active" else ~active)
    windows = record_windows(timezone.now())
    if slug == "scorecards":
        selected = Q(pk__in=[])
        for team in SupportTeam.objects.filter(pk__in=qs.values("engineer__team_id").distinct()):
            dates = record_windows(timezone.now(), Repository.team_fact(team))
            selected |= Q(
                engineer__team=team,
                week_start__gte=dates["last_eight"] if view == "watch" else dates["last_week"],
                week_start__lte=dates["last_week"],
            )
        qs = qs.filter(selected)
        if view == "watch":
            qs = qs.filter(overall_status__in=("watch", "needs_support"))
    elif slug == "quality-scores":
        qs = (
            qs.filter(engineer__is_active=True, engineer__left_on__isnull=True)
            if view == "active"
            else qs.filter(month__gte=windows["six_months"], month__lte=windows["today"])
        )
    elif slug == "coaching":
        qs = (
            qs.filter(author=request.user)
            if view == "mine"
            else qs.filter(follow_up_date__gte=windows["today"], follow_up_date__lte=windows["follow_up_end"])
        )
    elif slug == "holidays" and view == "upcoming":
        qs = qs.filter(date__gte=windows["today"], is_active=True)
    elif slug == "reminders":
        if view == "last_seven":
            qs = qs.filter(date__gte=windows["last_seven"], date__lte=windows["today"])
        for field in ("reminder_type", "channel", "result"):
            if form.cleaned_data[field]:
                qs = qs.filter(**{field: form.cleaned_data[field]})
    elif slug == "skill-ratings":
        records = list(qs.select_related("engineer", "skill__area"))
        facts = Repository.skill_facts(records)
        qs = qs.filter(
            pk__in=[row.pk for row, fact in zip(records, facts, strict=True) if rating_matches(fact, view)]
        )
    return qs, form


def scorecard_record(request, row, editable):
    form = RESOURCES["scorecards"].form()(request.POST or None, instance=row)
    can_recompute = has_role(request.user, "ops_admin")
    if request.method == "POST":
        action = request.POST.get("action", "comment")
        if action not in {"comment", "recompute"}:
            return HttpResponse("Unknown scorecard action.", status=400)
        if action == "recompute":
            from .admin_views import reauthentication_required

            reauthentication_required(request)
        if action == "recompute" or form.is_valid():
            try:
                expected = forms.IntegerField(min_value=1).clean(request.POST.get("version"))
                with transaction.atomic():
                    locked = WeeklyScorecard.objects.select_for_update().get(pk=row.pk)
                    check_version(locked, expected)
                    if action == "recompute":
                        row = snapshot([locked.engineer], locked.week_start)[0]
                    else:
                        locked.manager_comment = form.cleaned_data["manager_comment"]
                        locked.version += 1
                        locked.updated_by = request.user
                        locked.full_clean()
                        locked.save()
                        row = locked
                    SecurityEvent.objects.create(
                        user=request.user,
                        event="record_changed",
                        detail={"resource": "scorecards", "id": str(row.pk), "action": action},
                    )
            except ValidationError as error:
                form.add_error(None, error.messages)
            else:
                messages.success(request, "Week recomputed." if action == "recompute" else "Comment saved.")
                return redirect(request.path)
    sections = [
        (title, [(key, row.kpi_detail.get(key, {})) for key in keys])
        for title, keys in (("Core KPIs", CORE), ("Level KPIs", LEVEL))
    ]
    return render(
        request,
        "console/scorecard_record.html",
        {
            "title": "Weekly scorecard",
            "row": row,
            "sections": sections,
            "form": form,
            "editable": editable,
            "can_recompute": can_recompute,
        },
    )


@require_http_methods(["GET", "POST"])
def resource(request, slug, pk=None):
    if slug not in RESOURCES:
        raise Http404
    spec = RESOURCES[slug]
    if request.path.startswith("/console/admin/"):
        require(request.user, "admin")
    if slug in {"settings", "jobs"}:
        require(request.user, "admin")
    elif spec.reference:
        require(request.user, "reference")
    elif not (can(request.user, "reviewer") or has_role(request.user, "leadership_viewer")):
        raise PermissionDenied("Use your personal portal to view your own records.")
    if slug == "coaching" and not can(request.user, "reviewer"):
        raise PermissionDenied("Coaching notes are private.")
    qs = personal_queryset(spec, request.user)
    if slug == "schedule-days":
        qs = qs.defer("availability", "notes").annotate(
            public_availability=Repository.schedule_availability(request.user)
        )
    row = get_object_or_404(qs, pk=pk) if pk else None
    if row and request.GET.get("record_tab", "record") not in {"record", "history"}:
        return HttpResponse("Unknown record tab.", status=400)
    if row and request.GET.get("record_tab") == "history":
        return record_history(request, slug, row)
    editable = can_edit_resource(request.user, slug, row)
    if request.method == "POST" and not editable:
        raise PermissionDenied("This record is read-only.")
    if isinstance(row, WeeklyScorecard):
        return scorecard_record(request, row, editable)
    if (
        slug == "evidence"
        and row
        and row.engineer.user_id == request.user.pk
        and row.status in {"accepted", "not_accepted"}
        and request.method == "POST"
    ):
        raise PermissionDenied("Reviewed evidence is read-only. Add new evidence for a new assessment.")
    editing = request.method == "POST" or pk is not None or request.GET.get("new") == "1"
    if not editable and pk is None and editing:
        raise PermissionDenied("You cannot create these records.")
    if not editing:
        try:
            qs, filters = resource_views(request, slug, qs)
        except ValidationError as error:
            return HttpResponse("; ".join(error.messages), status=400)
        search = request.GET.get("search", "")[:100]
        if search:
            names = {field.name for field in spec.model._meta.fields}
            searchable = names & {
                "name",
                "full_name",
                "alias",
                "title",
                "exam_code",
                "cycle",
                "key",
                "job_code",
            }
            query = Q()
            for name in sorted(searchable):
                query |= Q(**{name + "__icontains": search})
            if "engineer" in names:
                query |= Q(engineer__full_name__icontains=search)
            qs = qs.filter(query)
        columns = spec.columns
        sort = request.GET.get("sort") or {
            "scorecards": "-week_start",
            "quality-scores": "-month",
            "coaching": "-date",
            "reminders": "-date",
            "holidays": "date",
        }.get(slug, columns[0])
        if sort.lstrip("-") not in columns:
            return HttpResponse("Unknown sort column.", status=400)
        qs = qs.order_by(sort, "pk")
        if request.GET.get("format") == "csv":
            return csv_response(
                request.user,
                slug,
                columns,
                (
                    [value_for(obj, field, request.user) for field in columns]
                    for obj in qs.iterator(chunk_size=1000)
                ),
            )
        page = Paginator(qs, 50).get_page(request.GET.get("page"))
        return render(
            request,
            "console/list.html",
            {
                "title": spec.title,
                "filters": filters,
                "import_kind": {"quality-scores": "quality", "holidays": "holidays"}.get(slug)
                if has_role(request.user, "ops_admin")
                else None,
                "slug": slug,
                "columns": columns,
                "headers": [
                    {
                        "field": field,
                        "next": "-" + field if sort == field else field,
                        "order": "ascending"
                        if sort == field
                        else "descending"
                        if sort == "-" + field
                        else "none",
                    }
                    for field in columns
                ],
                "page": page,
                "rows": [(obj.pk, [value_for(obj, f, request.user) for f in columns]) for obj in page],
                "can_create": can_edit_resource(request.user, slug)
                and slug not in {"settings", "jobs", "scorecards"},
            },
        )
    if row and not editable:
        details = []
        for field in dict.fromkeys((*spec.columns, *spec.fields)):
            if slug == "schedule-days" and field == "notes" and not can(request.user, "read_reason", row):
                continue
            value = value_for(row, field, request.user)
            display = getattr(row, f"get_{field}_display", None)
            if field == "availability":
                value = dict(AVAILABILITY).get(value, value)
            elif display:
                value = display()
            elif hasattr(value, "display_name"):
                value = value.display_name
            details.append((field, value))
        return render(
            request,
            "console/read_only.html",
            {"title": spec.title, "details": details, "editable": False, "record_navigation": True},
        )
    form_class = spec.form()
    restricted_fields: tuple[str, ...] | None = None
    if not has_role(request.user, "ops_admin"):
        if slug == "engineers":
            restricted_fields = ("career_level", "depth_area")
        elif slug == "evidence" and row and row.engineer.user_id != request.user.pk:
            restricted_fields = ("status",)
    if restricted_fields is not None:
        if request.method == "POST" and any(
            field in request.POST for field in spec.fields if field not in restricted_fields
        ):
            raise PermissionDenied("You cannot change these protected record fields.")
        from teamscorecard.core.forms import secure_formfield

        form_class = forms.modelform_factory(
            spec.model, fields=restricted_fields, formfield_callback=secure_formfield
        )
    form = form_class(request.POST or None, instance=row)
    if slug == "teams":
        form.fields["time_zone"] = forms.ChoiceField(
            choices=[(name, name) for name in sorted(available_timezones())],
            label="IANA time zone",
        )
        form.fields["working_days"] = forms.TypedMultipleChoiceField(
            choices=list(
                enumerate(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"))
            ),
            coerce=int,
            required=False,
            widget=forms.CheckboxSelectMultiple,
            label="Working days (custom)",
            help_text="Select at least one day when the work week is Custom.",
        )
        managers = User.objects.filter(is_active=True, groups__name="team_manager").distinct()
        for name in ("manager", "technical_advisor"):
            reviewer_field = form.fields[name]
            if not isinstance(reviewer_field, forms.ModelChoiceField):
                raise TypeError("Team reviewers must be role-scoped choices.")
            reviewer_field.queryset = managers
        form.fields["reminder_time"].widget = forms.TimeInput(
            format="%H:%M", attrs={"type": "time", "step": 60}
        )
    if slug == "engineers" and "left_on" in form.fields:
        form.fields[
            "left_on"
        ].help_text = (
            "Recording a leaving date immediately deactivates the linked account, even for a future date."
        )
    if restricted_fields == ("status",):
        status_field = form.fields["status"]
        if not isinstance(status_field, forms.ChoiceField):
            raise TypeError("Evidence status must be a choice field.")
        status_field.choices = [("accepted", "Accepted"), ("not_accepted", "Not accepted")]
    if slug == "schedule-days" and row and row.leave_request_id:
        form.fields["confirm_leave_override"] = forms.BooleanField(
            label="Confirm overriding this approved leave day", required=True
        )
    if "engineer" in form.fields:
        form.fields["engineer"].queryset = scope_engineers(request.user)
        if row is None and request.GET.get("engineer"):
            try:
                form.initial["engineer"] = form.fields["engineer"].clean(request.GET["engineer"])
            except ValidationError as error:
                return HttpResponse("; ".join(error.messages), status=400)
    if request.method == "POST":
        if not editable:
            raise PermissionDenied("This record is read-only.")
        if form.is_valid():
            saved = form.save(commit=False)
            if hasattr(saved, "engineer"):
                require(request.user, "write", saved)
            if slug == "coaching":
                saved.author = request.user
            if slug == "certifications":
                saved.exam_code = saved.exam_code.upper()
            if slug == "evidence":
                if (
                    row is None
                    and not has_role(request.user, "ops_admin")
                    and saved.evidence_type != "panel_defence"
                ):
                    raise PermissionDenied(
                        "Engineers submit their own evidence. Reviewers can add only Panel defence evidence."
                    )
                if saved.engineer.user_id == request.user.pk and (
                    saved.evidence_type in {"certification", "panel_defence"}
                    or saved.status in {"accepted", "not_accepted"}
                ):
                    raise PermissionDenied(
                        "Certifications belong in Certifications; evidence acceptance requires an independent reviewer."
                    )
                if saved.status in {"accepted", "not_accepted"}:
                    require(request.user, "accept", saved)
            try:
                with transaction.atomic():
                    if slug == "engineers" and has_role(request.user, "ops_admin"):
                        from teamscorecard.accounts.services import lock_account_administration

                        lock_account_administration()
                    if row and hasattr(saved, "version"):
                        locked = spec.model._default_manager.select_for_update().get(pk=row.pk)
                        if not isinstance(locked, Record):
                            raise TypeError("Console resources must support versioned records.")
                        try:
                            expected = int(request.POST.get("version", ""))
                        except ValueError as exc:
                            raise ValidationError("A valid version is required.") from exc
                        check_version(locked, expected)
                        if (
                            isinstance(locked, Engineer)
                            and locked.user_id
                            and saved.user_id != locked.user_id
                        ):
                            raise ValidationError(
                                "A linked account cannot be changed here; use account administration."
                            )
                        if (
                            slug == "evidence"
                            and isinstance(locked, PromotionEvidence)
                            and locked.engineer.user_id == request.user.pk
                            and locked.status in {"accepted", "not_accepted"}
                        ):
                            raise PermissionDenied("Reviewed evidence is read-only.")
                        if hasattr(saved, "engineer_id") and saved.engineer_id != getattr(
                            locked, "engineer_id", None
                        ):
                            raise ValidationError("The engineer on an existing record cannot be changed.")
                        if isinstance(locked, ScheduleDay):
                            if saved.date != locked.date:
                                raise ValidationError(
                                    "An existing schedule date cannot be changed; edit the intended cell."
                                )
                            if locked.leave_request_id and not form.cleaned_data.get(
                                "confirm_leave_override"
                            ):
                                raise ValidationError("Confirm overriding this approved leave day.")
                        saved.version = locked.version + 1
                    if slug == "schedule-days":
                        saved.source = "manual"
                    if slug in {"settings", "jobs"}:
                        from .admin_views import reauthentication_required

                        reauthentication_required(request)
                    if slug == "settings":
                        from teamscorecard.core.defaults import DEFAULTS

                        if saved.key not in DEFAULTS:
                            raise PermissionDenied(
                                "Operational evidence and heartbeat values cannot be edited."
                            )
                    if slug == "jobs" and saved.enabled and saved.job_code not in {"F1", "F5"}:
                        from django.conf import settings

                        if not settings.EMAIL_HOST or not settings.DEFAULT_FROM_EMAIL:
                            raise ValidationError(
                                "Configure SMTP and a sender before enabling notification jobs."
                            )
                    saved.updated_by = request.user
                    saved.full_clean()
                    if isinstance(saved, Engineer) and has_role(request.user, "ops_admin"):
                        from teamscorecard.accounts.services import offboard_engineer

                        if saved.left_on is not None or not saved.is_active:
                            from .admin_views import reauthentication_required

                            reauthentication_required(request)
                        offboard_engineer(request.user, saved)
                    saved.save()
                    if slug == "evidence" and saved.status in {"accepted", "not_accepted"}:
                        from teamscorecard.career.services import accept_evidence

                        saved = accept_evidence(
                            request.user, saved.pk, saved.version, saved.status == "accepted"
                        )
                    form.save_m2m()
                    SecurityEvent.objects.create(
                        user=request.user,
                        event="record_changed",
                        detail={"resource": slug, "id": str(saved.pk)},
                    )
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(request, "Changes saved.")
                return redirect(request.path.rsplit("/", 1)[0] if pk else request.path)
    return render(
        request,
        "form.html",
        {
            "title": spec.title,
            "form": form,
            "editable": editable,
            "version": getattr(row, "version", None),
            "record_navigation": bool(row),
        },
    )


@require_http_methods(["GET"])
def calendar(request):
    form = PeriodForm(request.GET)
    if not form.is_valid():
        return render(request, "form.html", {"title": "Choose schedule dates", "form": form}, status=400)
    teams = SupportTeam.objects.filter(is_active=True)
    team_id = request.GET.get("team")
    if team_id:
        team = get_object_or_404(teams, pk=team_id)
        people = Engineer.objects.filter(team=team, is_active=True).select_related("team")
    else:
        people = Engineer.objects.filter(is_active=True).select_related("team")
        team = None
    # This surface exposes only the public directory and reason-masked schedules, not performance.
    viewer = Engineer.objects.filter(user=request.user).select_related("team").first()
    today = team_today(Repository.team_fact(viewer.team), timezone.now()) if viewer else timezone.now().date()
    anchor = form.cleaned_data["date"] or today
    if not within_schedule_horizon(anchor, today):
        return HttpResponse("Choose a schedule within one year.", status=400)
    repo = Repository(
        list(people),
        day_offset(anchor, -7),
        day_offset(anchor, 14),
        schedule_only=True,
        viewer=request.user,
    )
    fact = next(iter(repo.engineers.values()), None)
    window = schedule_window(fact.team if fact and team else None, anchor)
    days = window["days"]
    try:
        selected_day = forms.DateField(required=False).clean(request.GET.get("day"))
    except ValidationError:
        return HttpResponse("Choose a valid roster day.", status=400)
    if selected_day is not None and selected_day not in days:
        return HttpResponse("Choose a roster day in the visible two-week window.", status=400)
    rows = []
    editable_teams = (
        set(managed_teams(request.user).values_list("pk", flat=True))
        if can(request.user, "reviewer")
        else set()
    )
    for e in repo.people:
        ef = repo.engineers[str(e.pk)]
        cells = []
        for day in days:
            row = repo.schedules.get((str(e.pk), day))
            label = schedule_label(ef, day, row)
            cells.append(
                {
                    "date": day,
                    "label": label,
                    "working": row.is_working if row else is_team_working_day(ef.team, day),
                }
            )
        rows.append(
            {
                "engineer": e,
                "cells": cells,
                "editable": e.team_id in editable_teams,
                "can_open": (can(request.user, "reviewer") or has_role(request.user, "leadership_viewer"))
                and can(request.user, "read", e),
            }
        )
    staff: list[CalendarStaff] = []
    for t in teams:
        tf = next((e.team for e in repo.engineers.values() if e.team.id == str(t.pk)), None)
        if tf:
            staff.append(
                {
                    "team": t,
                    "cells": [staffing(tf, d, tuple(repo.engineers.values()), repo.schedules) for d in days],
                }
            )
    return render(
        request,
        "console/calendar.html",
        {
            "title": "Team schedule",
            "days": days,
            "rows": rows,
            "staffing": staff,
            "teams": teams,
            "period_form": form,
            "window": window,
            "selected_team": team,
            "selected_day": selected_day,
            "anchor": anchor,
            "can_edit_calendar": bool(editable_teams),
            "day_staffing": [
                {"team": item["team"], "staff": item["cells"][days.index(selected_day)]} for item in staff
            ]
            if selected_day
            else [],
            "roster": day_roster(tuple(repo.engineers.values()), selected_day, repo.schedules)
            if selected_day
            else None,
        },
    )


@console_access
@require_http_methods(["GET", "POST"])
def matrix(request):
    if request.method == "POST":
        require(request.user, "reviewer")
    people = scope_engineers(request.user, True)

    class MatrixFilters(forms.Form):
        team = forms.ModelChoiceField(
            queryset=SupportTeam.objects.filter(engineer__in=people).distinct(), required=False
        )
        area = forms.ModelChoiceField(queryset=SkillArea.objects.filter(is_active=True), required=False)
        critical = forms.BooleanField(required=False)
        mode = forms.ChoiceField(
            choices=[
                ("validated", "Validated"),
                ("self", "Self-assessed"),
                ("gap", "Gap to target"),
                ("pending", "Pending validation"),
            ]
        )
        engineer = forms.ModelChoiceField(queryset=people, required=False)
        skill = forms.ModelChoiceField(
            queryset=Skill.objects.filter(is_active=True, area__is_active=True), required=False
        )

    params = request.GET.copy()
    params.setdefault("mode", "validated")
    filters = MatrixFilters(params)
    if not filters.is_valid():
        return render(request, "form.html", {"title": "Skill Matrix filters", "form": filters}, status=400)
    if filters.cleaned_data["team"]:
        people = people.filter(team=filters.cleaned_data["team"])
    selected_person = filters.cleaned_data["engineer"]
    origin = request.GET.get("origin", "matrix")
    if origin not in {"matrix", "engineer360"} or (origin == "engineer360" and not selected_person):
        return HttpResponse("Choose a valid skill editor origin.", status=400)
    if selected_person and not people.filter(pk=selected_person.pk).exists():
        return HttpResponse("Choose an engineer in the selected team.", status=400)
    ratings = Repository.ratings(people)
    if request.method == "POST":

        class ValidateForm(forms.Form):
            id = forms.UUIDField(required=False)
            engineer = forms.ModelChoiceField(queryset=people, required=False)
            skill = forms.ModelChoiceField(
                queryset=Skill.objects.filter(is_active=True, area__is_active=True), required=False
            )
            version = forms.IntegerField(min_value=0)
            validated_level = forms.IntegerField(min_value=0, max_value=4)
            target_level = forms.IntegerField(min_value=0, max_value=4)
            evidence = forms.CharField(max_length=400, required=False)
            development_action = forms.CharField(max_length=400, required=False)

        form = ValidateForm(request.POST)
        if not form.is_valid():
            return render(request, "form.html", {"title": "Validate skill", "form": form}, status=400)
        try:
            values = {
                f: form.cleaned_data[f]
                for f in ("validated_level", "target_level", "evidence", "development_action")
            }
            if form.cleaned_data["id"]:
                save_rating(
                    request.user, form.cleaned_data["id"], form.cleaned_data["version"], values, validate=True
                )
            elif form.cleaned_data["engineer"] and form.cleaned_data["skill"]:
                from teamscorecard.skills.services import validate_cell

                validate_cell(
                    request.user,
                    form.cleaned_data["engineer"],
                    form.cleaned_data["skill"],
                    form.cleaned_data["version"],
                    values,
                )
            else:
                raise ValidationError("Choose an engineer and skill cell.")
        except ValidationError as error:
            return HttpResponse("; ".join(error.messages), status=409)
        if origin == "engineer360":
            return redirect(f"/console/engineers/{selected_person.pk}?tab=skills")
        return redirect(request.path + ("?" + request.GET.urlencode() if request.GET else ""))
    skills = Skill.objects.filter(is_active=True, area__is_active=True).select_related("area")
    if filters.cleaned_data["area"]:
        skills = skills.filter(area=filters.cleaned_data["area"])
    if filters.cleaned_data["critical"]:
        skills = skills.filter(is_critical=True)
    from teamscorecard.core.defaults import setting

    rows: list[MatrixSkill] = []
    selected_skill = filters.cleaned_data["skill"]
    rating_map = {(r.engineer_id, r.skill_id): r for r in ratings}
    for skill in skills:
        selected = [r for r in ratings if r.skill_id == skill.pk]
        rows.append(
            {
                "skill": skill,
                "coverage": coverage(
                    Repository.skill_facts(selected), setting("COVERAGE_LEVEL"), skill.min_coverage
                ),
                "ratings": [
                    {
                        "row": r,
                        "gap": skill_gap(Repository.skill_facts([r])[0]),
                        "editable": can(request.user, "validate", r),
                        "pending": pending_validation(Repository.skill_facts([r])[0]),
                    }
                    for r in selected
                ],
            }
        )
    grid = []
    for person in people:
        cells = []
        for item in rows:
            row = rating_map.get((person.pk, item["skill"].pk))
            fact = Repository.skill_facts([row])[0] if row else None
            pending = pending_validation(fact) if fact else False
            mode = filters.cleaned_data["mode"]
            value = (
                (
                    skill_gap(fact)
                    if mode == "gap" and fact is not None
                    else row.self_level
                    if mode == "self"
                    else row.validated_level
                )
                if row
                else None
            )
            query = params.copy()
            query["engineer"], query["skill"] = str(person.pk), str(item["skill"].pk)
            cells.append(
                {
                    "value": value,
                    "pending": pending,
                    "self_level": row.self_level if row else None,
                    "url": "?" + query.urlencode(),
                }
            )
        if filters.cleaned_data["mode"] != "pending" or any(cell["pending"] for cell in cells):
            grid.append({"engineer": person, "cells": cells})
    editor = next((item for item in rows if selected_skill and item["skill"].pk == selected_skill.pk), None)
    if editor and selected_person:
        editor = {
            **editor,
            "ratings": [r for r in editor["ratings"] if r["row"].engineer_id == selected_person.pk],
        }
    return render(
        request,
        "console/matrix.html",
        {
            "title": "Skill Matrix",
            "summary": skill_analysis(
                tuple(Repository.engineer_fact(person) for person in people),
                Repository.skill_definitions(filters.cleaned_data["area"], filters.cleaned_data["critical"]),
                Repository.skill_facts(ratings),
                setting("COVERAGE_LEVEL"),
            ),
            "rows": rows,
            "grid": grid,
            "filters": filters,
            "mode": filters.cleaned_data["mode"],
            "editor": editor,
            "selected_person": selected_person,
            "can_validate_new": bool(selected_person and can(request.user, "validate", selected_person)),
        },
    )


@console_access
@require_http_methods(["GET", "POST"])
def engineer_detail(request, pk):
    person = get_object_or_404(scope_engineers(request.user), pk=pk)
    tab = request.GET.get("tab", "summary")
    if tab == "profile" or request.method == "POST":
        return resource(request, "engineers", pk=pk)
    if tab not in {
        "summary",
        "logs",
        "schedule",
        "skills",
        "leave",
        "scorecards",
        "coaching",
        "analytics",
        "career",
    }:
        return HttpResponse("Unknown Engineer 360 tab.", status=400)
    if tab == "coaching" and not can(request.user, "reviewer"):
        raise PermissionDenied("Coaching notes are private.")
    from teamscorecard.myday.views import scorecard_context

    context = scorecard_context(person, {}, viewer=request.user)
    from teamscorecard.scorecards.models import QualityScore, WeeklyScorecard

    context.update(
        {
            "title": f"Engineer 360 - {person.full_name}",
            "tab": tab,
            "can_edit_profile": can_edit_resource(request.user, "engineers", person),
            "is_ops": has_role(request.user, "ops_admin"),
        }
    )
    if tab == "summary":
        context["recent_snapshots"] = (
            WeeklyScorecard.objects.visible_to(request.user)
            .filter(engineer=person)
            .order_by("-week_start")[:4]
        )
        ratings = Repository.skill_facts(context["ratings"])
        context["open_items"] = [
            {
                "key": "logs",
                "label": "Returned logs",
                "count": DailyLog.objects.visible_to(request.user)
                .filter(engineer=person, status="returned")
                .count(),
            },
            {
                "key": "leave",
                "label": "Pending leave",
                "count": LeaveRequest.objects.visible_to(request.user)
                .filter(engineer=person, status="requested")
                .count(),
            },
            {
                "key": "skills",
                "label": "Pending validations",
                "count": sum(pending_validation(row) for row in ratings),
            },
        ]
    if context["is_ops"]:
        from allauth.mfa.models import Authenticator

        context["authenticator_count"] = Authenticator.objects.filter(
            user=person.user, type__in=("totp", "webauthn")
        ).count()
    pagination = []
    if tab == "coaching":
        from teamscorecard.scorecards.models import CoachingNote

        context["notes"] = Paginator(
            CoachingNote.objects.visible_to(request.user).filter(engineer=person).order_by("-date", "-pk"),
            50,
        ).get_page(request.GET.get("page"))
        pagination.append(("page", "Coaching notes", context["notes"]))
    elif tab == "logs":
        rows = DailyLog.objects.visible_to(request.user).filter(engineer=person)
        status = request.GET.get("status", "all")
        if status not in {"all", "returned", "submitted", "approved", "draft"}:
            return HttpResponse("Unknown log status.", status=400)
        if status != "all":
            rows = rows.filter(status=status)
        context["logs"] = Paginator(rows.order_by("-log_date"), 50).get_page(request.GET.get("page"))
        pagination.append(("page", "Daily logs", context["logs"]))
    elif tab == "analytics":
        return redirect(f"/analytics/engineer/{person.pk}")
    elif tab == "skills":
        from teamscorecard.skills.models import SkillRating

        context["ratings"] = Paginator(
            SkillRating.objects.visible_to(request.user)
            .filter(engineer=person)
            .select_related("skill__area", "engineer")
            .order_by("skill__name", "pk"),
            50,
        ).get_page(request.GET.get("page"))
        context["rating_rows"] = [
            {
                "row": row,
                "editable": person.is_active
                and person.left_on is None
                and can(request.user, "validate", row),
            }
            for row in context["ratings"]
        ]
        pagination.append(("page", "Skill ratings", context["ratings"]))
    elif tab == "leave":
        leave_page = Paginator(
            LeaveRequest.objects.visible_to(request.user)
            .filter(engineer=person)
            .defer("leave_type")
            .annotate(visible_type=Repository.leave_reason(request.user))
            .order_by("-start_date", "-pk"),
            50,
        ).get_page(request.GET.get("page"))
        context["leave_rows"] = [{"row": row, "reason": row.visible_type} for row in leave_page]
        pagination.append(("page", "Leave requests", leave_page))
    elif tab == "scorecards":
        context["snapshots"] = Paginator(
            WeeklyScorecard.objects.visible_to(request.user).filter(engineer=person).order_by("-week_start"),
            50,
        ).get_page(request.GET.get("snapshot_page"))
        context["quality_rows"] = Paginator(
            QualityScore.objects.visible_to(request.user).filter(engineer=person).order_by("-month"),
            50,
        ).get_page(request.GET.get("quality_page"))
        pagination.extend(
            [
                ("snapshot_page", "Weekly snapshots", context["snapshots"]),
                ("quality_page", "Quality scores", context["quality_rows"]),
            ]
        )
        context["can_add_quality"] = can_edit_resource(request.user, "quality-scores")
    elif tab == "career":
        context["readiness"] = Repository.readiness(person, timezone.now().date())
        context["certifications"] = Paginator(
            person.certification_set.order_by("-earned_on", "pk"), 50
        ).get_page(request.GET.get("certification_page"))
        context["evidence"] = Paginator(
            person.promotionevidence_set.order_by("-created_at", "pk"), 50
        ).get_page(request.GET.get("evidence_page"))
        pagination.extend(
            [
                ("certification_page", "Certifications", context["certifications"]),
                ("evidence_page", "Promotion evidence", context["evidence"]),
            ]
        )
    pagers = []
    for key, title, page in pagination:
        previous = request.GET.copy()
        following = request.GET.copy()
        if page.has_previous():
            previous[key] = str(page.previous_page_number())
        if page.has_next():
            following[key] = str(page.next_page_number())
        pagers.append(
            {
                "title": title,
                "page": page,
                "previous": "?" + previous.urlencode() if page.has_previous() else None,
                "next": "?" + following.urlencode() if page.has_next() else None,
            }
        )
    context["pagers"] = pagers
    return render(request, "console/engineer.html", context)


@console_access
@require_http_methods(["GET", "POST"])
def planner(request):
    editable = can(request.user, "reviewer")
    if request.method == "POST" and not editable:
        raise PermissionDenied("The schedule planner is read-only.")

    teams = managed_teams(request.user) if editable else SupportTeam.objects.filter(is_active=True)

    class PlannerFilters(forms.Form):
        team = forms.ModelChoiceField(queryset=teams, required=False)
        date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
        view = forms.ChoiceField(choices=PLANNER_VIEWS)

    params = request.GET.copy()
    params.setdefault("view", "week")
    filters = PlannerFilters(params, auto_id="planner-filter-%s")
    if not filters.is_valid():
        return render(request, "form.html", {"title": "Schedule filters", "form": filters}, status=400)
    selected_team = filters.cleaned_data["team"]
    team_fact = Repository.team_fact(selected_team) if selected_team else None
    today = team_today(team_fact, timezone.now()) if team_fact else timezone.now().date()
    anchor = filters.cleaned_data["date"] or today
    view = filters.cleaned_data["view"]
    try:
        window = planner_window(team_fact, anchor, view, today)
    except ValueError as error:
        return HttpResponse(str(error), status=400)

    class PlannerForm(forms.Form):
        team = forms.ModelChoiceField(queryset=managed_teams(request.user))
        date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
        action = forms.ChoiceField(choices=[("fill", "Fill week from defaults"), ("publish", "Publish week")])

    form = PlannerForm(request.POST or None, initial={"team": selected_team, "date": anchor})
    if request.method == "POST" and form.is_valid():
        team, action_date = form.cleaned_data["team"], form.cleaned_data["date"]
        try:
            action_fact = Repository.team_fact(team)
            action_window = planner_window(
                action_fact, action_date, "week", team_today(action_fact, timezone.now())
            )
            start = action_window["start"]
            if not Engineer.objects.filter(team=team, is_active=True, left_on__isnull=True).exists():
                raise ValidationError("This team has no active engineers.")
            if form.cleaned_data["action"] == "publish":
                import uuid

                from teamscorecard.jobs.tasks import execute

                run = JobRun.objects.create(
                    job_code="F8", team=team, run_date=start, slot="publish-" + str(uuid.uuid4())
                )
                execute.defer(run_id=str(run.pk))
                messages.success(request, "Schedule publication queued.")
            else:
                result = fill_week(request.user, team, action_date)
                messages.success(
                    request,
                    f"Missing days filled: {result['created']} created, {result['preserved']} existing days preserved.",
                )
        except (ValidationError, ValueError) as error:
            form.add_error(None, error if isinstance(error, ValidationError) else str(error))
        else:
            return redirect(
                "/console/schedule?" + urlencode({"team": team.pk, "date": start, "view": "week"})
            )
    people = scope_engineers(request.user, True)
    if selected_team:
        people = people.filter(team=selected_team)
    repo = Repository(
        list(people.order_by("full_name", "pk")),
        window["days"][0],
        window["days"][-1],
        schedule_only=True,
        viewer=request.user,
    )
    grid = planner_grid(
        tuple(repo.engineers.values()), window["days"], repo.schedules, away_only=view == "away"
    )
    metadata = repo.planner_metadata(include_notes=editable)
    people_by_id = {str(person.pk): person for person in repo.people}
    source_labels = dict(ScheduleDay._meta.get_field("source").flatchoices)
    rows = []
    for row in grid["rows"]:
        person = people_by_id[row["engineer_id"]]
        for cell in row["cells"]:
            record = metadata.get((str(person.pk), cell["date"]), {})
            cell.update(
                pk=record.get("pk"),
                shift=record.get("shift__name") or person.default_shift,
                notes=record.get("notes", ""),
                source=source_labels.get(record.get("source"), "Team defaults"),
            )
        rows.append({"engineer": person, "cells": row["cells"]})
    if request.GET.get("format") == "csv":
        return csv_response(
            request.user,
            "schedule-planner",
            ["Engineer", "Date", "Availability", "Shift", "Hours", "Source", *["Notes"] * editable],
            [
                [
                    row["engineer"].full_name,
                    cell["date"],
                    dict(AVAILABILITY).get(cell["label"], cell["label"]),
                    cell["shift"],
                    cell["hours"],
                    cell["source"],
                    *[cell["notes"]] * editable,
                ]
                for row in rows
                for cell in row["cells"]
                if cell["visible"]
            ],
        )
    return render(
        request,
        "console/planner.html",
        {
            "title": "Schedule planner",
            "form": form,
            "filters": filters,
            "editable": editable,
            "start": window["days"][0],
            "anchor": anchor,
            "window": window,
            "days": window["days"],
            "rows": rows,
            "views": PLANNER_VIEWS,
            "view": view,
            "selected_team": selected_team,
            "availability": grid["availability"],
            "can_import": has_role(request.user, "ops_admin"),
            "publications": JobRun.objects.filter(
                job_code="F8",
                team__in=teams,
                **({"team": selected_team} if selected_team else {}),
            )
            .select_related("team")
            .order_by("-created_at")[:10],
        },
    )


@require_http_methods(["GET"])
def config_index(request):
    require(request.user, "reference")
    return render(
        request,
        "console/config.html",
        {
            "title": "Configuration",
            "resources": [
                (key, spec.title)
                for key, spec in RESOURCES.items()
                if spec.reference and (key not in {"settings", "jobs"} or has_role(request.user, "ops_admin"))
            ],
        },
    )


@require_http_methods(["GET"])
def directory(request):
    require(request.user, "directory")
    columns = ("full_name", "team", "job_role", "work_mode", "primary_queue")
    people = (
        Engineer.objects.filter(is_active=True, left_on__isnull=True)
        .only("pk", "full_name", "team__name", "job_role__name", "work_mode", "primary_queue__name")
        .select_related("team", "job_role", "primary_queue")
    )
    search = request.GET.get("search", "")[:100]
    if search:
        people = people.filter(Q(full_name__icontains=search) | Q(team__name__icontains=search))
    sort = request.GET.get("sort", "full_name")
    if sort.lstrip("-") not in columns:
        return HttpResponse("Unknown sort column.", status=400)
    people = people.order_by(sort, "pk")
    if request.GET.get("format") == "csv":
        return csv_response(
            request.user,
            "directory",
            columns,
            (
                [value_for(person, field, request.user) for field in columns]
                for person in people.iterator(chunk_size=1000)
            ),
        )
    page = Paginator(people, 50).get_page(request.GET.get("page"))
    return render(
        request,
        "console/list.html",
        {
            "title": "Engineer directory",
            "columns": columns,
            "headers": [
                {
                    "field": field,
                    "next": "-" + field if sort == field else field,
                    "order": "ascending"
                    if sort == field
                    else "descending"
                    if sort == "-" + field
                    else "none",
                }
                for field in columns
            ],
            "page": page,
            "rows": [
                (None, [value_for(person, field, request.user) for field in columns]) for person in page
            ],
            "can_create": False,
        },
    )
