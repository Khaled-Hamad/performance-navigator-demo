from django import forms
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from teamscorecard.accounts.policy import can
from teamscorecard.console.views import scope_engineers
from teamscorecard.core.defaults import setting
from teamscorecard.core.exports import csv_response
from teamscorecard.myday.views import scorecard_context
from teamscorecard.org.models import JobRole, SkillArea, SupportTeam, Workload
from teamscorecard.rules.calendar import (
    analytics_range_allowed,
    analytics_schedule_window,
    analytics_week,
    team_today,
    week_offset,
)
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.workforce import schedule_analysis, skill_analysis

from .reporting import report

PAGES = {
    "overview": ("P1", "Team Overview"),
    "time": ("P3", "Utilization & Time"),
    "cases": ("P4", "Cases & Backlog"),
    "schedule": ("P5", "Schedule & Availability"),
    "skills": ("P6", "Skill Matrix"),
    "data-quality": ("P7", "Data Quality & Compliance"),
    "engineer-360": ("P8", "Engineer 360"),
    "certifications": ("O3", "Certifications & renewals"),
}


@require_GET
def schedule_page(request):
    people = scope_engineers(request.user, request.GET.get("include_left") != "1")

    class ScheduleFilters(forms.Form):
        team = forms.ModelMultipleChoiceField(
            queryset=SupportTeam.objects.filter(engineer__in=people).distinct(),
            required=False,
        )
        start = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
        end = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
        date = forms.DateField(required=False, widget=forms.HiddenInput)
        availability = forms.ChoiceField(
            required=False,
            choices=[
                ("", "All availability"),
                ("office", "Office"),
                ("remote", "Remote"),
                ("on_call", "On-call"),
                ("training", "Training"),
                ("away", "Away"),
                ("public_holiday", "Public holiday"),
                ("off", "Off"),
                ("not_scheduled", "Not scheduled"),
            ],
        )

    form = ScheduleFilters(request.GET)
    if not form.is_valid():
        return render(
            request, "form.html", {"title": "Choose schedule analytics filters", "form": form}, status=400
        )
    selected_teams = list(form.cleaned_data["team"])
    if selected_teams:
        people = people.filter(team__in=selected_teams)
    viewer = people.filter(user=request.user).first()
    today = team_today(Repository.team_fact(viewer.team), timezone.now()) if viewer else timezone.now().date()
    try:
        window = analytics_schedule_window(
            today,
            Repository.team_fact(selected_teams[0]) if len(selected_teams) == 1 else None,
            form.cleaned_data["start"],
            form.cleaned_data["end"],
            form.cleaned_data["date"],
        )
    except ValueError as error:
        return HttpResponse(str(error), status=400)
    display_params = request.GET.copy()
    for field in ("start", "end"):
        if not form.cleaned_data[field]:
            display_params[field] = window[field].isoformat()
    form.data = display_params
    repo = Repository(list(people), window["start"], window["end"], schedule_only=True, viewer=request.user)
    data = schedule_analysis(
        tuple(repo.engineers.values()),
        window["days"],
        repo.schedules,
        form.cleaned_data["availability"],
    )
    team_names = {str(person.team_id): person.team.name for person in repo.people}
    data["staffing_days"] = tuple(
        {**row, "team": team_names[row["team_id"]]} for row in data["staffing_days"]
    )
    leave = repo.upcoming_leave(request.user, today)
    if request.GET.get("format") == "csv":
        table = request.GET.get("table", "matrix")
        if table == "summary":
            return csv_response(
                request.user,
                "schedule-summary",
                ["Metric", "Value"],
                [
                    ["Average availability %", data["average_availability"]],
                    ["Days below minimum", data["days_below_minimum"]],
                ],
            )
        if table == "matrix":
            return csv_response(
                request.user,
                "schedule-matrix",
                ["Engineer", "Day", "Availability"],
                [
                    [row["name"], cell["date"], cell["label"]]
                    for row in data["schedule_matrix"]
                    for cell in row["cells"]
                    if cell["matches"]
                ],
            )
        if table == "staffing":
            return csv_response(
                request.user,
                "daily-staffing",
                [
                    "Team",
                    "Day",
                    "Available for cases",
                    "Active engineers",
                    "Team working day",
                    "Availability %",
                    "Minimum",
                    "Below minimum",
                    "Estimate",
                ],
                [
                    [
                        row[key]
                        for key in (
                            "team",
                            "date",
                            "available",
                            "active",
                            "working",
                            "percent",
                            "minimum",
                            "below_minimum",
                            "estimate",
                        )
                    ]
                    for row in data["staffing_days"]
                ],
            )
        if table == "leave":
            return csv_response(
                request.user,
                "upcoming-leave",
                ["Engineer", "Type", "From", "To", "Working days", "Status"],
                [
                    [row.name, row.leave_type, row.start_date, row.end_date, row.working_days, row.status]
                    for row in leave
                ],
            )
        return HttpResponse("Choose a valid schedule analytics table.", status=400)
    return render(
        request,
        "analytics/schedule.html",
        {
            **data,
            **window,
            "filters": form,
            "upcoming_leave": leave,
            "pages": PAGES.items(),
            "data_as_of": timezone.now(),
        },
    )


@require_GET
def skills_page(request):
    people = scope_engineers(request.user, request.GET.get("include_left") != "1")

    class SkillFilters(forms.Form):
        team = forms.ModelMultipleChoiceField(
            queryset=SupportTeam.objects.filter(engineer__in=people).distinct(),
            required=False,
        )
        area = forms.ModelChoiceField(queryset=SkillArea.objects.filter(is_active=True), required=False)
        critical = forms.BooleanField(required=False, label="Critical only")

    form = SkillFilters(request.GET)
    if not form.is_valid():
        return render(
            request, "form.html", {"title": "Choose skill analytics filters", "form": form}, status=400
        )
    if form.cleaned_data["team"]:
        people = people.filter(team__in=form.cleaned_data["team"])
    people = list(people)
    facts = Repository.skill_definitions(form.cleaned_data["area"], form.cleaned_data["critical"])
    data = skill_analysis(
        tuple(Repository.engineer_fact(person) for person in people),
        facts,
        Repository.skill_facts(Repository.ratings(people)),
        setting("COVERAGE_LEVEL"),
    )
    coverage_chart = [
        {"name": row["skill"].name, "proficient": row["proficient"], "minimum": row["minimum"]}
        for row in data["coverage_rows"]
    ]
    if request.GET.get("format") == "csv":
        table = request.GET.get("table", "matrix")
        if table == "summary":
            return csv_response(
                request.user,
                "skill-summary",
                ["Metric", "Value"],
                [
                    [key, data[key]]
                    for key in (
                        "single_points",
                        "skills_below_minimum",
                        "coverage_percent",
                        "average_gap",
                        "ratings_pending",
                    )
                ],
            )
        if table == "matrix":
            return csv_response(
                request.user,
                "skill-matrix",
                ["Engineer", "Skill", "Validated", "Self", "Target", "Pending validation"],
                [
                    [
                        row["name"],
                        cell["skill"],
                        cell["value"],
                        cell["self_level"],
                        cell["target"],
                        cell["pending"],
                    ]
                    for row in data["skill_matrix"]
                    for cell in row["cells"]
                ],
            )
        if table == "coverage":
            return csv_response(
                request.user,
                "skill-coverage",
                ["Skill", "Area", "Proficient", "Minimum", "Below minimum", "Single point of failure"],
                [
                    [
                        row["skill"].name,
                        row["skill"].area,
                        row["proficient"],
                        row["minimum"],
                        row["below_minimum"],
                        row["single_point_of_failure"],
                    ]
                    for row in data["coverage_rows"]
                ],
            )
        if table in {"gaps", "growth"}:
            return csv_response(
                request.user,
                f"skill-{table}",
                ["Engineer", "Skill", "Area", "Validated", "Target", "Gap", "Development action"],
                [
                    [
                        row[key]
                        for key in (
                            "name",
                            "skill",
                            "area",
                            "validated",
                            "target",
                            "gap",
                            "development_action",
                        )
                    ]
                    for row in data["skill_gaps" if table == "gaps" else "growth_wishes"]
                ],
            )
        return HttpResponse("Choose a valid skill analytics table.", status=400)
    return render(
        request,
        "analytics/skills.html",
        {
            **data,
            "filters": form,
            "coverage_chart": coverage_chart,
            "pages": PAGES.items(),
            "data_as_of": timezone.now(),
        },
    )


@require_GET
def engineer(request, pk, *, selection_form=None):
    person = get_object_or_404(scope_engineers(request.user), pk=pk)
    if not can(request.user, "read", person):
        raise Http404
    try:
        calendar_key = request.GET.get("calendar", "team")
        if calendar_key not in {"team", "analytics"}:
            raise ValidationError("Choose a team or analytics calendar.")
        weeks = (
            forms.IntegerField(min_value=1, max_value=8).clean(request.GET.get("weeks") or 1)
            if calendar_key == "analytics"
            else 1
        )
        context = scorecard_context(
            person,
            request.GET,
            analytics_calendar=calendar_key == "analytics",
            analytics_weeks=weeks,
            viewer=request.user,
        )
    except (ValidationError, ValueError) as error:
        return HttpResponse(str(error), status=400)
    context["title"] = f"Engineer {'360' if selection_form else 'Scorecard'} - {person.full_name}"
    context["viewer_owns"] = person.user_id == request.user.pk
    context["engineer_analytics"] = True
    context["analytics_selection"] = selection_form
    context["navigation_engineer"] = person.pk if selection_form else None
    context["scope_parameters"] = []
    if selection_form:
        context["scope_parameters"] = [
            ("engineer", person.pk),
            *[("team", team.pk) for team in selection_form.cleaned_data["team"]],
            *[
                (key, selection_form.cleaned_data[key].pk)
                for key in ("role", "workload")
                if selection_form.cleaned_data[key]
            ],
        ]
    context["analytics_back"] = "/analytics/overview" if can(request.user, "analytics") else "/my"
    if request.GET.get("format") == "csv":
        return csv_response(
            request.user,
            "engineer-scorecard",
            ["KPI", "Value", "Target", "Status"],
            [[key, row["value"], row["target"], row["status"]] for key, row in context["kpis"]],
        )
    return render(request, "myday/scorecard.html", context)


@require_GET
def page(request, page="overview"):
    if page not in PAGES:
        raise Http404
    if not can(request.user, "analytics") and page != "engineer-360":
        raise PermissionDenied("Engineers can open only their own Engineer Scorecard and Engineer 360.")
    if page == "schedule":
        return schedule_page(request)
    if page == "skills":
        return skills_page(request)
    people = scope_engineers(
        request.user, page in {"overview", "data-quality"} and request.GET.get("include_left") != "1"
    )
    engineer_choices = people.select_related(None).only("full_name")

    class Filters(forms.Form):
        team = forms.ModelMultipleChoiceField(
            queryset=SupportTeam.objects.filter(engineer__in=people).distinct(), required=False
        )
        role = forms.ModelChoiceField(queryset=JobRole.objects.all(), required=False)
        workload = forms.ModelChoiceField(queryset=Workload.objects.all(), required=False)
        engineer = forms.ModelChoiceField(queryset=engineer_choices, required=False)
        weeks = forms.IntegerField(min_value=1, max_value=8, required=False)

    filters = Filters(request.GET)
    if page in {"engineer-360", "certifications"}:
        filters.fields.pop("weeks")
    if not filters.is_valid():
        return render(
            request, "form.html", {"title": "Choose valid analytics filters", "form": filters}, status=400
        )
    scope = {
        name: value
        for name, value in (
            ("team_id__in", request.GET.getlist("team")),
            ("job_role_id", request.GET.get("role")),
            ("primary_queue_id", request.GET.get("workload")),
            ("pk", request.GET.get("engineer")),
        )
        if value
    }
    if scope:
        people = people.filter(**scope)
    if page == "engineer-360":
        person = people.filter(user=request.user).first() or people.order_by("full_name", "pk").first()
        if person is None:
            return render(
                request, "empty.html", {"title": "Engineer 360", "explanation": "No engineer in this scope."}
            )
        engineer_field = filters.fields["engineer"]
        if not isinstance(engineer_field, forms.ModelChoiceField):
            raise TypeError("Engineer selection must use scoped model choices.")
        engineer_field.empty_label = f"Current selection: {person.full_name}"
        return engineer(request, person.pk, selection_form=filters)
    if page == "certifications":
        from teamscorecard.career.views import renewals

        return renewals(request, people, scope_form=filters)
    from teamscorecard.myday.forms import PeriodForm

    form = PeriodForm(request.GET)
    form.fields["mode"] = forms.ChoiceField(choices=[("week", "Analytics week")], required=False)
    if not form.is_valid():
        return render(request, "form.html", {"title": "Choose a reporting week", "form": form}, status=400)
    today = timezone.now().date()
    start = analytics_week(form.cleaned_data["date"] or week_offset(today, -1))
    if not analytics_range_allowed(start, today):
        return HttpResponse("Choose a reporting period within the last three years.", status=400)
    weeks = (filters.cleaned_data["weeks"] or 8) if page in {"time", "cases", "data-quality"} else 1
    people = list(
        people.select_related(None)
        .select_related("team")
        .only(
            "full_name",
            "job_role",
            "start_date",
            "left_on",
            "capacity_hours",
            "career_level",
            "is_active",
            "team__office",
            "team__time_zone",
            "team__work_week",
            "team__working_days",
            "team__standard_hours",
            "team__min_staffing",
        )
    )
    export = request.GET.get("format") == "csv"
    data = report(
        request.user,
        people,
        today,
        form.cleaned_data["date"],
        weeks,
        include_cases=page == "cases",
        include_quality=page == "data-quality",
        include_time=page == "time" or export,
    )
    rows = [
        {
            "engineer": person,
            "score": data["scores"][str(person.pk)],
            "level_kpis": [
                (key, data["scores"][str(person.pk)]["detail"].get(key)) for key in data["level_columns"]
            ],
            "period_start": data["periods"][str(person.pk)][0],
        }
        for person in people
    ]
    if export:
        table = request.GET.get("table", "engineer")
        if table not in {
            "engineer",
            "summary",
            "utilization",
            "category-trends",
            "trends",
            "time-matrix",
            "pareto",
            "nonproductive",
            "case-summary",
            "escalations",
            "backlog",
            "quality-summary",
            "compliance-matrix",
            "reminder-trends",
            "outstanding",
            "anomalies",
        }:
            return HttpResponse("Choose a valid analytics table export.", status=400)
        if table in {"case-summary", "escalations", "backlog"} and page != "cases":
            return HttpResponse("Open Cases & Backlog for case-detail exports.", status=400)
        if (
            table in {"quality-summary", "compliance-matrix", "reminder-trends", "outstanding", "anomalies"}
            and page != "data-quality"
        ):
            return HttpResponse("Open Data Quality & Compliance for quality-detail exports.", status=400)
        if table == "summary":
            return csv_response(
                request.user,
                f"{page}-summary",
                ["KPI", "Value", "Target", "Previous period", "Change", "Status"],
                [
                    [row["key"], row["value"], row["target"], row["previous"], row["change"], row["status"]]
                    for row in data["overview_cards"]
                ],
            )
        if table == "utilization":
            return csv_response(
                request.user,
                f"{page}-utilization",
                ["Engineer", "Utilization %", "Target %", "Status"],
                [
                    [
                        row["engineer"].full_name,
                        row["score"]["detail"]["utilization"]["value"],
                        row["score"]["detail"]["utilization"]["target"],
                        row["score"]["detail"]["utilization"]["status"],
                    ]
                    for row in rows
                ],
            )
        if table == "category-trends":
            return csv_response(
                request.user,
                f"{page}-category-trends",
                ["Week", "Category", "Hours"],
                [
                    [row["week"], key, hours]
                    for row in data["category_trends"]
                    for key, hours in row["category_hours"].items()
                ],
            )
        if table == "trends":
            return csv_response(
                request.user,
                f"{page}-trends",
                [
                    "Week",
                    "New",
                    "Resolved",
                    "Net flow",
                    "Backlog",
                    "Utilization %",
                    "FCR %",
                    "Handle time hours",
                ],
                [
                    [
                        row[key]
                        for key in (
                            "week",
                            "new_cases",
                            "cases_resolved",
                            "net_flow",
                            "open_backlog",
                            "utilization",
                            "fcr",
                            "aht",
                        )
                    ]
                    for row in data["trends"]
                ],
            )
        if table == "time-matrix":
            return csv_response(
                request.user,
                f"{page}-time-matrix",
                ["Engineer", "Category", "Hours", "Share of logged time %"],
                [
                    [row["name"], cell["name"], cell["hours"], cell["share"]]
                    for row in data["time_matrix"]
                    for cell in row["cells"]
                ],
            )
        if table == "pareto":
            return csv_response(
                request.user,
                f"{page}-pareto",
                ["Category", "Hours", "Cumulative share %"],
                [[row["name"], row["hours"], row["cumulative_pct"]] for row in data["pareto"]],
            )
        if table == "nonproductive":
            return csv_response(
                request.user,
                f"{page}-nonproductive",
                [
                    "Engineer",
                    "Non-productive hours",
                    "Non-productive share %",
                    "Logged hours",
                    "Training hours",
                ],
                [
                    [row["name"], row["hours"], row["share"], row["logged_hours"], row["training_hours"]]
                    for row in data["nonproductive_by_engineer"]
                ],
            )
        if table == "quality-summary":
            return csv_response(
                request.user,
                "quality-summary",
                ["Metric", "Value", "Target", "Status"],
                [
                    [row["key"], row["value"], row.get("target"), row.get("status")]
                    for row in data["quality_summary"]
                ],
            )
        if table == "compliance-matrix":
            return csv_response(
                request.user,
                "compliance-matrix",
                ["Engineer", "Week", "Through", "Compliance %", "Target %", "Status"],
                [
                    [row["name"], cell["week"], cell["end"], cell["value"], cell["target"], cell["status"]]
                    for row in data["compliance_matrix"]
                    for cell in row["cells"]
                ],
            )
        if table == "reminder-trends":
            return csv_response(
                request.user,
                "reminder-trends",
                [
                    "Week",
                    "Messages sent",
                    "Final logs",
                    "Reminded engineer-days",
                    "Reminded final days",
                    "Completed %",
                ],
                [
                    [
                        row[key]
                        for key in (
                            "week",
                            "messages_sent",
                            "logs_completed",
                            "reminded_days",
                            "reminded_final_days",
                            "completed_pct",
                        )
                    ]
                    for row in data["reminder_trends"]
                ],
            )
        if table in {"outstanding", "anomalies"}:
            return csv_response(
                request.user,
                table,
                [
                    "Engineer",
                    "Day",
                    "Status" if table == "outstanding" else "Anomaly",
                    "Hours",
                    "Productive hours",
                ],
                [
                    [
                        row["engineer"],
                        row["date"],
                        row["status"] if table == "outstanding" else row["reasons"],
                        row["hours"],
                        row["productive_hours"],
                    ]
                    for row in data["outstanding_logs" if table == "outstanding" else "anomalies"]
                ],
            )
        if table == "case-summary":
            return csv_response(
                request.user,
                f"{page}-case-summary",
                ["KPI", "Value", "Target", "Status"],
                [
                    [row["key"], row["value"], row.get("target"), row["status"]]
                    for row in data["case_summary"]
                ],
            )
        if table == "escalations":
            return csv_response(
                request.user,
                f"{page}-escalations",
                ["Workload", "Distinct case numbers", "Hours", "Entries without case numbers"],
                [
                    [row["workload"], row["distinct_cases"], row["hours"], row["unidentified_entries"]]
                    for row in data["escalation_workloads"]
                ],
            )
        if table == "backlog":
            return csv_response(
                request.user,
                f"{page}-backlog",
                ["Engineer", "Backlog", "Target", "Status"],
                [
                    [
                        row["engineer"].full_name,
                        row["score"]["detail"]["open_backlog"]["value"],
                        row["score"]["detail"]["open_backlog"]["target"],
                        row["score"]["detail"]["open_backlog"]["status"],
                    ]
                    for row in rows
                ],
            )
        return csv_response(
            request.user,
            page,
            ["Engineer", "KPI", "Value", "Target", "Status"],
            [
                [row["engineer"].full_name, k, v["value"], v["target"], v["status"]]
                for row in rows
                for k, v in row["score"]["detail"].items()
            ],
        )
    if not scope:
        engineer_field = filters.fields["engineer"]
        if not isinstance(engineer_field, forms.ModelChoiceField):
            raise TypeError("Engineer selection must use scoped model choices.")
        engineer_field.choices = [
            ("", engineer_field.empty_label),
            *((person.pk, person.full_name) for person in people),
        ]
    export_query = request.GET.copy()
    export_query["format"] = "csv"
    return render(
        request,
        "analytics/report.html",
        {
            **data,
            "title": PAGES[page][1],
            "page_code": PAGES[page][0],
            "page_key": page,
            "rows": rows,
            "utilization_chart": [
                {"name": row["engineer"].full_name, **row["score"]["detail"]["utilization"]} for row in rows
            ],
            "backlog_chart": [
                {"name": row["engineer"].full_name, **row["score"]["detail"]["open_backlog"]} for row in rows
            ],
            "filters": filters,
            "export_query": export_query.urlencode(),
            "start": data["report_start"],
            "end": data["report_end"],
            "period_form": form,
            "pages": PAGES.items(),
        },
    )
