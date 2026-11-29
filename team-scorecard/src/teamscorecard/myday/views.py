from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import F
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from teamscorecard.accounts.policy import can, has_role, require
from teamscorecard.core.defaults import setting
from teamscorecard.core.forms import uuid_record
from teamscorecard.daylog.models import DailyLog
from teamscorecard.daylog.services import COUNTERS, StaleRecord, normalize_entries, save_day
from teamscorecard.notify.models import Notification
from teamscorecard.org.models import Engineer, Skill, WorkCategory
from teamscorecard.rules.calendar import (
    analytics_period,
    analytics_week,
    day_offset,
    log_navigation,
    period,
    schedule_label,
    scorecard_navigation,
    team_today,
    upcoming_days,
    week_end,
    week_offset,
    week_start,
)
from teamscorecard.rules.engine import CORE, LEVEL, divide
from teamscorecard.rules.operations import home_day, home_rows, home_window
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.validation import editable_date, validate_day
from teamscorecard.rules.workforce import leave_calendar, leave_working_days, review_due
from teamscorecard.schedule.models import LeaveRequest
from teamscorecard.schedule.services import decide_leave, request_leave
from teamscorecard.skills.models import SkillRating
from teamscorecard.skills.services import save_rating

from .forms import DayForm, EntryFormSet, LeaveDatesForm, LeaveForm, PeriodForm


def own_engineer(request):
    return get_object_or_404(
        Engineer.objects.select_related("team", "job_role", "default_shift"), user=request.user
    )


def engineer_today(engineer):
    return team_today(Repository.team_fact(engineer.team, ()), timezone.now())


def landing(request):
    if Engineer.objects.filter(user=request.user).exists():
        return redirect("/my")
    if can(request.user, "reviewer"):
        return redirect("/console")
    if has_role(request.user, "leadership_viewer"):
        return redirect("/analytics/overview")
    return render(
        request,
        "empty.html",
        {
            "title": "Welcome",
            "explanation": "We couldn't find your engineer profile. Ask your team lead to add you with your sign-in email.",
        },
    )


@require_http_methods(["GET"])
def home(request):
    engineer = Engineer.objects.select_related("team").filter(user=request.user).first()
    if not engineer:
        return render(
            request,
            "empty.html",
            {
                "title": "My day",
                "explanation": "We couldn't find your engineer profile. Ask your team lead to add you with your sign-in email.",
            },
        )
    today = engineer_today(engineer)
    backfill = setting("BACKFILL_DAYS")
    repo = Repository([engineer], *home_window(today, backfill), viewer=request.user)
    facts = repo.day_facts(engineer.pk)
    current = facts[-1]
    log = repo.logs.get((str(engineer.pk), today))
    person = repo.engineers[str(engineer.pk)]
    start = week_start(person.team, today)
    score = repo.score(engineer.pk, start, today).payload()
    return render(
        request,
        "myday/home.html",
        {
            "title": "My day",
            "engineer": engineer,
            "today": today,
            "day": current,
            "log": log,
            **home_rows(person, facts, repo.schedules, today, backfill),
            "today_card": home_day(
                current,
                schedule_label(person, today, repo.schedules.get((person.id, today))),
            ),
            "score": score,
            "kpis": score["detail"].items(),
            "upcoming_leave": LeaveRequest.objects.filter(engineer=engineer, end_date__gte=today)
            .exclude(status__in=["rejected", "cancelled"])
            .order_by("start_date")[:6],
            "next_holiday": Repository.next_holiday(engineer, today),
            "offer_push": request.session.pop("offer_push", False) and bool(settings.VAPID_PUBLIC_KEY),
        },
    )


@require_http_methods(["GET", "POST"])
def log_day(request):
    return day_editor(request, own_engineer(request))


def entry_values(formset):
    return [
        {
            "category_id": str(row["category"].pk),
            "hours": row["hours"],
            "case_number": row["case_number"],
            "notes": row["notes"],
            "severity": row["severity"],
            "workload_id": str(row["workload"].pk) if row["workload"] else "",
        }
        for row in formset.cleaned_data
        if row and not row.get("DELETE")
    ]


@require_POST
def day_preview(request):
    try:
        identity = forms.UUIDField(required=False).clean(request.POST.get("preview_engineer"))
    except ValidationError:
        return render(request, "myday/day_preview.html", {"errors": ["Choose a valid engineer."]}, status=400)
    engineer = (
        get_object_or_404(Engineer.objects.visible_to(request.user).select_related("team"), pk=identity)
        if identity
        else own_engineer(request)
    )
    require(request.user, "write", engineer)
    form, formset = DayForm(request.POST), EntryFormSet(request.POST, prefix="entries")
    valid_form, valid_entries = form.is_valid(), formset.is_valid()
    errors = [
        message
        for item in [form, *formset.forms]
        for messages in item.errors.values()
        for message in messages
    ] + list(formset.non_form_errors())
    context: dict[str, object] = {"errors": errors}
    if valid_form and valid_entries:
        day = form.cleaned_data["date"]
        reviewer = can(request.user, "reviewer") and engineer.user_id != request.user.pk
        window = setting("REVIEW_WINDOW_DAYS" if reviewer else "BACKFILL_DAYS")
        log = DailyLog.objects.filter(engineer=engineer, log_date=day).first()
        if not editable_date(day, engineer_today(engineer), window, bool(log and log.status == "approved")):
            raise PermissionDenied("This date is outside the editing window or has been approved.")
        try:
            entries = normalize_entries(entry_values(formset))
        except ValidationError as error:
            return render(request, "myday/day_preview.html", {"errors": error.messages}, status=400)
        result = validate_day(
            entries,
            form.cleaned_data["cases_resolved"],
            form.cleaned_data["fcr_cases"],
            form.cleaned_data["highlights"],
            form.cleaned_data["blockers"],
            max_hours=Decimal(setting("MAX_DAY_HOURS")),
            warn_hours=Decimal(setting("WARN_DAY_HOURS")),
            case_pattern=setting("CASE_NUMBER_PATTERN"),
        )
        planned = Repository([engineer], day, day).day_facts(engineer.pk)[0].planned_hours
        context = {
            "total": result.total,
            "productive": result.productive,
            "utilization_preview": divide(result.productive, planned, 100),
            "errors": list(result.errors),
            "warnings": result.warnings,
        }
    return render(request, "myday/day_preview.html", context, status=400 if context["errors"] else 200)


def day_editor(request, engineer, day_override=None, return_url="/my"):
    today = engineer_today(engineer)
    date_form = PeriodForm(request.GET)
    if not date_form.is_valid():
        return render(request, "form.html", {"title": "Choose a date", "form": date_form}, status=400)
    day = day_override or date_form.cleaned_data["date"] or today
    log = DailyLog.objects.filter(engineer=engineer, log_date=day).first()
    initial = {"date": day, "version": log.version if log else 0, "backlog": 0}
    if log:
        initial.update({f: getattr(log, f) for f in (*COUNTERS, "highlights", "blockers")})
        entries = [
            {
                "category": r.category_id,
                "hours": r.hours,
                "case_number": r.case_number,
                "severity": r.severity,
                "workload": r.workload_id,
                "notes": r.notes,
            }
            for r in log.entries.all()
        ]
    else:
        previous = DailyLog.objects.filter(engineer=engineer, log_date__lt=day).order_by("-log_date").first()
        initial["backlog"] = previous.backlog if previous else 0
        entries = []
    if not entries and not (log and log.status == "approved"):
        entries = [{"category": c.pk, "hours": 0} for c in WorkCategory.objects.filter(is_active=True)]
    form = DayForm(request.POST or None, initial=initial)
    formset = EntryFormSet(request.POST or None, initial=entries, prefix="entries")
    status = 200
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        if day_override is not None and form.cleaned_data["date"] != day_override:
            form.add_error("date", "The date of an existing log cannot be changed.")
            return render(request, "form.html", {"title": "Invalid log date", "form": form}, status=400)
        raw = entry_values(formset)
        first_submission = (
            request.POST.get("intent") == "submit"
            and engineer.user_id == request.user.pk
            and not DailyLog.objects.filter(engineer=engineer, status__in=["submitted", "approved"]).exists()
        )
        try:
            row, warnings = save_day(
                request.user,
                engineer,
                form.cleaned_data["date"],
                form.cleaned_data["version"],
                {f: form.cleaned_data[f] for f in COUNTERS},
                raw,
                form.cleaned_data["highlights"],
                form.cleaned_data["blockers"],
                request.POST.get("intent") == "submit",
            )
        except ValidationError as error:
            form.add_error(None, error)
            status = 409 if isinstance(error, StaleRecord) else 400
        else:
            if first_submission:
                request.session["offer_push"] = True
            messages.success(request, "Day submitted." if row.status == "submitted" else "Draft saved.")
            for warning in warnings:
                messages.warning(request, warning)
            return redirect(return_url)
    repo = Repository([engineer], day, day)
    reviewer = can(request.user, "reviewer") and engineer.user_id != request.user.pk
    window = setting("REVIEW_WINDOW_DAYS" if reviewer else "BACKFILL_DAYS")
    return render(
        request,
        "myday/log.html",
        {
            "title": "Log my day",
            "form": form,
            "formset": formset,
            "engineer": engineer,
            "log": log,
            "day": day,
            "planned": repo.day_facts(engineer.pk)[0].planned_hours,
            "read_only": not editable_date(day, today, window, bool(log and log.status == "approved")),
            "navigation": log_navigation(day, today, window) if engineer.user_id == request.user.pk else None,
            "today": today,
            "total": log.total_hours if log else 0,
            "productive": log.productive_hours if log else 0,
            "utilization_preview": log.utilization_pct if log else None,
        },
        status=status,
    )


def scorecard_context(engineer, params, *, analytics_calendar=False, analytics_weeks=1, viewer=None):
    team = Repository.team_fact(engineer.team)
    today = team_today(team, timezone.now())
    form = PeriodForm(params)
    if not form.is_valid():
        raise ValidationError("Choose a valid period.")
    requested_analytics_calendar = analytics_calendar
    mode = form.cleaned_data["mode"] or "week"
    analytics_calendar = analytics_calendar and mode != "month"
    if analytics_calendar:
        today = timezone.now().date()
        start, end = analytics_period(today, form.cleaned_data["date"], analytics_weeks)
    else:
        start, end = period(
            team,
            today,
            mode,
            form.cleaned_data["date"],
        )
    latest = analytics_week(today) if analytics_calendar else week_start(team, today)
    upcoming = upcoming_days(team_today(team, timezone.now()))
    repo = Repository(
        [engineer],
        min(start, day_offset(latest, -56)),
        max(upcoming[-1], end),
        viewer=viewer,
    )
    score = repo.score(engineer.pk, start, end)
    payload = score.payload()
    team = repo.engineers[str(engineer.pk)].team
    trend = []
    for offset in range(8, 0, -1):
        week = week_offset(latest, -offset)
        weekly_score = repo.score(engineer.pk, week, week_end(week)).payload()
        trend.append(
            {
                "week": week.isoformat(),
                "utilization": weekly_score["values"]["utilization"],
                "target": weekly_score["detail"]["utilization"]["target"],
                "new_cases": weekly_score["totals"]["new_cases"],
                "cases_resolved": weekly_score["values"]["cases_resolved"],
                "fcr": weekly_score["values"]["fcr"],
            }
        )
    return {
        "title": "My scorecard",
        "engineer": engineer,
        "start": start,
        "end": end,
        "period_form": form,
        "period_mode": mode,
        "navigation": scorecard_navigation(team, today, start, end, mode, analytics=analytics_calendar),
        "navigation_engineer": None,
        "use_analytics_calendar": requested_analytics_calendar,
        "analytics_calendar": analytics_calendar,
        "analytics_weeks": analytics_weeks,
        "viewer_owns": True,
        "score": payload,
        "kpis": payload["detail"].items(),
        "core_kpis": tuple((key, value) for key, value in payload["detail"].items() if key in CORE),
        "level_kpis": tuple(
            (key, value)
            for key, value in payload["detail"].items()
            if key in LEVEL and value["target"] is not None
        ),
        "trend": trend,
        "schedule": repo.schedule_table(engineer.pk, upcoming),
        "ratings": SkillRating.objects.filter(engineer=engineer).select_related("skill__area"),
        "final_logs": [
            log
            for (_, day), log in repo.logs.items()
            if start <= day <= end and log.status in {"submitted", "approved"}
        ],
        "days": [d for d in repo.day_facts(engineer.pk) if start <= d.date <= end],
        "log_links": [
            {"day": day, "log": repo.logs.get((str(engineer.pk), day.date))}
            for day in repo.day_facts(engineer.pk)
            if start <= day.date <= end
        ],
        "snapshot": None
        if analytics_calendar
        else engineer.weeklyscorecard_set.filter(week_start=start).first(),
    }


@require_http_methods(["GET", "POST"])
def scorecard(request):
    engineer = own_engineer(request)
    if request.method == "POST":
        from teamscorecard.scorecards.models import WeeklyScorecard

        row = uuid_record(WeeklyScorecard, request.POST.get("snapshot"), engineer=engineer)
        row.acknowledged, row.acknowledged_at = True, timezone.now()
        row.save(update_fields=["acknowledged", "acknowledged_at"])
        return redirect("/my/scorecard")
    try:
        context = scorecard_context(engineer, request.GET, viewer=request.user)
    except (ValidationError, ValueError) as error:
        return render(
            request, "empty.html", {"title": "Invalid period", "explanation": str(error)}, status=400
        )
    return render(request, "myday/scorecard.html", context)


@require_http_methods(["GET", "POST"])
def leave(request):
    engineer = own_engineer(request)
    today = engineer_today(engineer)
    identity = Repository.engineer_fact(engineer)
    try:
        month = forms.DateField(required=False).clean(request.GET.get("month")) or today
        calendar = leave_calendar(identity, month, today, setting("LEAVE_AHEAD_DAYS"), {}, ())
    except (ValidationError, ValueError) as error:
        return render(
            request, "empty.html", {"title": "Choose a calendar month", "explanation": str(error)}, status=400
        )
    form = LeaveForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            request_leave(
                request.user,
                engineer,
                form.cleaned_data["leave_type"],
                form.cleaned_data["start_date"],
                form.cleaned_data["end_date"],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Leave request sent for review.")
            return redirect("/my/leave")
    repo = Repository(
        [engineer],
        min(calendar["month"], today),
        max(calendar["month_end"], calendar["upcoming"][-1]),
        schedule_only=True,
        viewer=request.user,
    )
    identity = repo.engineers[str(engineer.pk)]
    own_rows = {day: row for (_, day), row in repo.schedules.items()}
    calendar = leave_calendar(
        identity,
        month,
        today,
        setting("LEAVE_AHEAD_DAYS"),
        own_rows,
        Repository.leave_periods(engineer, calendar["month"], calendar["month_end"]),
    )
    schedule = repo.schedule_table(engineer.pk, calendar["upcoming"])
    return render(
        request,
        "myday/leave.html",
        {
            "title": "My schedule & leave",
            "engineer": engineer,
            "form": form,
            "calendar": calendar,
            "schedule": schedule,
            "requests": LeaveRequest.objects.filter(engineer=engineer).order_by("-start_date"),
        },
    )


@require_http_methods(["GET"])
def leave_preview(request):
    engineer = own_engineer(request)
    form = LeaveDatesForm(request.GET)
    if not form.is_valid():
        return render(request, "myday/leave_preview.html", {"form": form}, status=400)
    start, end = form.cleaned_data["start_date"], form.cleaned_data["end_date"]
    repo = Repository([engineer], start, end, schedule_only=True)
    count = len(
        leave_working_days(
            repo.engineers[str(engineer.pk)],
            start,
            end,
            {day: row for (_, day), row in repo.schedules.items()},
        )
    )
    return render(request, "myday/leave_preview.html", {"count": count})


@require_POST
def cancel_leave(request, pk):
    get_object_or_404(LeaveRequest, pk=pk, engineer__user=request.user)
    from .forms import DecisionForm

    form = DecisionForm(request.POST)
    if not form.is_valid() or form.cleaned_data["action"] != "cancel":
        return HttpResponse("A valid cancellation form is required.", status=400)
    try:
        decide_leave(request.user, pk, "cancel", form.cleaned_data["version"])
    except ValidationError as error:
        return HttpResponse("; ".join(error.messages), status=409)
    return redirect("/my/leave")


@require_http_methods(["GET", "POST"])
def skills(request):
    engineer = own_engineer(request)
    active_skills = (
        Skill.objects.filter(is_active=True, area__is_active=True)
        .select_related("area")
        .order_by("area__name", "name")
    )
    if request.method == "POST":
        from django import forms

        class RatingForm(forms.Form):
            id = forms.UUIDField(required=False)
            skill = forms.ModelChoiceField(queryset=active_skills, required=False)
            version = forms.IntegerField(min_value=0)
            self_level = forms.IntegerField(min_value=0, max_value=4)
            wants_to_grow = forms.BooleanField(required=False)

        form = RatingForm(request.POST)
        if not form.is_valid():
            return render(request, "form.html", {"form": form, "title": "Update self-assessment"}, status=400)
        try:
            values = {key: form.cleaned_data[key] for key in ("self_level", "wants_to_grow")}
            if form.cleaned_data["id"]:
                row = get_object_or_404(
                    SkillRating, pk=form.cleaned_data["id"], engineer=engineer, skill__in=active_skills
                )
                if form.cleaned_data["skill"] and row.skill_id != form.cleaned_data["skill"].pk:
                    return HttpResponse("Choose the matching self-assessment skill.", status=400)
                save_rating(request.user, row.pk, form.cleaned_data["version"], values)
            elif form.cleaned_data["skill"]:
                from teamscorecard.skills.services import assess_cell

                assess_cell(
                    request.user, engineer, form.cleaned_data["skill"], form.cleaned_data["version"], values
                )
            else:
                return HttpResponse("Choose a skill to assess.", status=400)
        except ValidationError as error:
            return HttpResponse("; ".join(error.messages), status=409)
        messages.success(request, "Self-assessment saved.")
        return redirect("/my/skills")
    existing = {
        row.skill_id: row
        for row in SkillRating.objects.filter(engineer=engineer, skill__in=active_skills).select_related(
            "engineer", "skill__area"
        )
    }
    ratings = [
        existing.get(skill.pk) or SkillRating(pk=None, engineer=engineer, skill=skill, version=0)
        for skill in active_skills
    ]
    today = engineer_today(engineer)
    return render(
        request,
        "myday/skills.html",
        {
            "title": "My skills",
            "ratings": ratings,
            "self_levels": (
                (0, "No knowledge"),
                (1, "Basic / triage"),
                (2, "Independent"),
                (3, "Expert"),
                (4, "Trainer / SME"),
            ),
            "review_due_count": sum(review_due(fact, today) for fact in Repository.skill_facts(ratings)),
        },
    )


@require_http_methods(["GET", "POST"])
def notifications(request):
    if request.method == "POST":
        row = uuid_record(Notification, request.POST.get("id"), user=request.user)
        row.read_at = timezone.now()
        row.save(update_fields=["read_at"])
        return redirect("/notifications")
    return render(
        request,
        "notifications.html",
        {
            "title": "Notifications",
            "notifications": Notification.objects.filter(user=request.user).order_by(
                F("read_at").asc(nulls_first=True), "-created_at"
            )[:100],
        },
    )
