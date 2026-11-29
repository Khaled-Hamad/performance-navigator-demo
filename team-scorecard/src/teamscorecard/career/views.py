from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from teamscorecard.accounts.policy import managed_teams, require
from teamscorecard.console.views import scope_engineers
from teamscorecard.core.defaults import setting
from teamscorecard.core.exports import csv_response
from teamscorecard.core.models import Record
from teamscorecard.daylog.services import check_version
from teamscorecard.myday.views import engineer_today, own_engineer
from teamscorecard.org.models import CertTrack, LadderRequirement
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.workforce import certification_dashboard, current_cycle
from teamscorecard.scorecards.models import CoachingNote

from .models import Certification, PromotionEvidence
from .services import panel_pack


@require_http_methods(["GET", "POST"])
def growth(request):
    engineer = own_engineer(request)
    today = engineer_today(engineer)
    if request.method == "POST":
        if request.POST.get("action") == "talk":
            manager = engineer.team.manager or engineer.team.technical_advisor
            from teamscorecard.notify.services import notify

            notify(
                manager,
                "Talk",
                f"{engineer.full_name} would like a career talk",
                "Please agree a time with the engineer.",
                f"/console/engineers/{engineer.pk}",
                engineer,
                manager=True,
            )
            content = f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Team ScoreCard//Career Talk//EN\r\nBEGIN:VEVENT\r\nUID:{engineer.pk}-{today}@teamscorecard\r\nDTSTAMP:{timezone.now():%Y%m%dT%H%M%SZ}\r\nSUMMARY:Career conversation - agree time with your manager\r\nDTSTART;VALUE=DATE:{today:%Y%m%d}\r\nSTATUS:TENTATIVE\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
            response = HttpResponse(content, content_type="text/calendar")
            response["Content-Disposition"] = 'attachment; filename="career-talk.ics"'
            return response
        raise PermissionDenied("Unknown growth action.")
    return render(
        request,
        "career/growth.html",
        {
            "title": "My growth",
            "engineer": engineer,
            "readiness": Repository.readiness(engineer, today),
            "certifications": Certification.objects.filter(engineer=engineer),
            "evidence": PromotionEvidence.objects.filter(engineer=engineer),
            "ladder": LadderRequirement.objects.filter(is_active=True),
            "shape": Repository.profile_shape(engineer),
            "quarter_record": Repository.track_record(engineer),
            "track_record": engineer.weeklyscorecard_set.order_by("-week_start")[:13],
            "shared_check_ins": CoachingNote.objects.filter(engineer=engineer, shared_with_engineer=True)
            .only("date", "title", "type", "summary", "agreed_actions", "follow_up_date")
            .order_by("-date", "-created_at", "-pk")[:20],
        },
    )


@require_http_methods(["GET", "POST"])
def own_record(request, kind, pk=None):
    if kind not in {"certification", "evidence"}:
        raise Http404
    engineer = own_engineer(request)
    from teamscorecard.console.resources import RESOURCES

    spec = RESOURCES["certifications" if kind == "certification" else "evidence"]
    obj = get_object_or_404(spec.model, engineer=engineer, pk=pk) if pk else None
    fields = [f for f in spec.fields if f != "engineer"]
    if kind == "evidence":
        fields = [f for f in fields if f != "status"]
    from teamscorecard.core.forms import secure_formfield

    Form = forms.modelform_factory(spec.model, fields=fields, formfield_callback=secure_formfield)
    form = Form(request.POST or None, instance=obj)
    form.fields["version_token"] = forms.IntegerField(
        min_value=0, initial=obj.version if isinstance(obj, Record) else 0, widget=forms.HiddenInput
    )
    if request.method == "POST" and form.is_valid():
        row = form.save(commit=False)
        if not isinstance(row, (Certification, PromotionEvidence)):
            raise TypeError("Unknown personal career record.")
        row.engineer = engineer
        if isinstance(row, PromotionEvidence):
            if row.evidence_type in {"certification", "panel_defence"}:
                form.add_error(
                    "evidence_type", "Use Certifications for exams. Panel defence is reviewer-only."
                )
            elif isinstance(obj, PromotionEvidence) and obj.status in {"accepted", "not_accepted"}:
                form.add_error(None, "Reviewed evidence is read-only. Add new evidence for a new assessment.")
            else:
                row.status = "submitted"
        else:
            row.exam_code = row.exam_code.upper()
        if not form.errors:
            row.updated_by = request.user
            try:
                with transaction.atomic():
                    if obj:
                        locked = spec.model._default_manager.select_for_update().get(
                            pk=obj.pk, engineer=engineer
                        )
                        if not isinstance(locked, Record):
                            raise TypeError("Career records must be versioned.")
                        check_version(locked, form.cleaned_data["version_token"])
                        if isinstance(locked, PromotionEvidence) and locked.status in {
                            "accepted",
                            "not_accepted",
                        }:
                            raise PermissionDenied("Reviewed evidence is read-only.")
                        row.version = locked.version + 1
                    row.full_clean()
                    row.save()
            except ValidationError as error:
                form.add_error(None, error)
            else:
                return redirect("/my/growth")
    return render(request, "form.html", {"title": f"Your {kind}", "form": form})


@require_http_methods(["GET", "POST"])
def promotion(request):
    require(request.user, "reviewer")
    people = scope_engineers(request.user, True)
    if request.method == "POST":
        if request.POST.get("action") in {"accept", "not_accepted"}:

            class EvidenceForm(forms.Form):
                evidence = forms.ModelChoiceField(queryset=PromotionEvidence.objects.visible_to(request.user))
                version = forms.IntegerField(min_value=1)

            review_form = EvidenceForm(request.POST)
            if not review_form.is_valid():
                return render(
                    request, "form.html", {"title": "Review evidence", "form": review_form}, status=400
                )
            from .services import accept_evidence

            try:
                accept_evidence(
                    request.user,
                    review_form.cleaned_data["evidence"].pk,
                    review_form.cleaned_data["version"],
                    request.POST["action"] == "accept",
                )
            except ValidationError as error:
                review_form.add_error(None, error)
                return render(
                    request, "form.html", {"title": "Review evidence", "form": review_form}, status=409
                )
            return redirect("/console/promotion")

        class PanelForm(forms.Form):
            engineer = forms.ModelChoiceField(queryset=people)
            panel_date = forms.DateField()
            share = forms.BooleanField(required=False)

        form = PanelForm(request.POST)
        if not form.is_valid():
            return render(request, "form.html", {"title": "Prepare panel pack", "form": form}, status=400)
        try:
            panel_pack(
                request.user,
                form.cleaned_data["engineer"],
                form.cleaned_data["panel_date"],
                form.cleaned_data["share"],
            )
        except ValidationError as error:
            form.add_error(None, error)
            return render(request, "form.html", {"title": "Prepare panel pack", "form": form}, status=400)
        messages.success(request, "Panel pack prepared. Sharing follows your explicit selection.")
        return redirect("/console/promotion")
    current = current_cycle(timezone.now().date())
    cycles = [current] + sorted(
        set(PromotionEvidence.objects.visible_to(request.user).values_list("cycle", flat=True)) - {current},
        reverse=True,
    )[:4]

    class FilterForm(forms.Form):
        team = forms.ModelChoiceField(queryset=managed_teams(request.user), required=False)
        cycle = forms.ChoiceField(choices=[(cycle, cycle) for cycle in cycles])
        mode = forms.ChoiceField(choices=[("candidates", "Candidates only"), ("everyone", "Everyone")])

    params = request.GET.copy()
    params.setdefault("cycle", current)
    params.setdefault("mode", "candidates")
    filters = FilterForm(params)
    if not filters.is_valid():
        return render(request, "form.html", {"title": "Promotion filters", "form": filters}, status=400)
    if filters.cleaned_data["team"]:
        people = people.filter(team=filters.cleaned_data["team"])
    rows = [
        {
            "engineer": e,
            "readiness": Repository.readiness(e, engineer_today(e)),
            "evidence": PromotionEvidence.objects.filter(engineer=e, cycle=filters.cleaned_data["cycle"]),
            "quarter_record": Repository.track_record(e),
            "independent": e.user_id != request.user.pk,
        }
        for e in people
        if filters.cleaned_data["mode"] == "everyone"
        or Repository.candidate_for(e, filters.cleaned_data["cycle"])
    ]
    return render(
        request,
        "career/promotion.html",
        {
            "title": "Promotion Readiness",
            "rows": rows,
            "panel_rules": setting("PANEL_RULES"),
            "filters": filters,
        },
    )


def renewals(request, people, *, scope_form=None):
    today = timezone.now().date()
    tiers = tuple(Certification._meta.get_field("tier").flatchoices)

    class RenewalFilters(forms.Form):
        tier = forms.ChoiceField(choices=[("", "All tiers"), *tiers], required=False)
        track = forms.ModelChoiceField(queryset=CertTrack.objects.all().order_by("name"), required=False)
        partner = forms.ChoiceField(
            choices=[("", "All partner-skilling statuses"), ("yes", "Yes"), ("no", "No")],
            required=False,
            label="Partner skilling",
        )

    filters = RenewalFilters(request.GET)
    if not filters.is_valid():
        return render(
            request, "form.html", {"title": "Choose valid renewal filters", "form": filters}, status=400
        )
    people = list(people)
    certs = Certification.objects.filter(engineer__in=people)
    if filters.cleaned_data["tier"]:
        certs = certs.filter(tier=filters.cleaned_data["tier"])
    if filters.cleaned_data["track"]:
        certs = certs.filter(track=filters.cleaned_data["track"])
    if filters.cleaned_data["partner"]:
        certs = certs.filter(partner_skilling=filters.cleaned_data["partner"] == "yes")
    data = certification_dashboard(
        Repository.renewal_people(people),
        Repository.renewal_facts(certs),
        today,
        tuple(key for key, _ in tiers),
        setting("RENEWAL_WINDOW_DAYS"),
    )
    export = request.GET.get("export", "certifications")
    if export not in {"certifications", "renewals", "coverage", "tiers", "retiring"}:
        return HttpResponse("Choose a valid certification export.", status=400)
    if request.GET.get("format") == "csv":
        if export == "coverage":
            headers = ["Track", "Engineers certified", "Coverage %", "Engineers in scope"]
            values = [
                [row["track"], row["engineers"], row["percent"], data["population_count"]]
                for row in data["coverage"]
            ]
        elif export == "tiers":
            headers = ["Team", *[label for _, label in tiers]]
            values = [[row["team"], *row["counts"].values()] for row in data["tiers"]]
        else:
            headers = [
                "Engineer",
                "Exam",
                "Title",
                "Tier",
                "Track",
                "Status",
                "Renewal",
                "Days to renewal",
                "Partner skilling",
                "Retiring",
            ]
            selected = (
                data["due"]
                if export == "renewals"
                else data["retiring"]
                if export == "retiring"
                else data["certifications"]
            )
            values = [
                [
                    row["engineer"].name,
                    row["cert"].exam_code,
                    row["cert"].title,
                    row["cert"].tier,
                    row["cert"].track,
                    row["cert"].status,
                    row["cert"].renewal_due,
                    row["days"],
                    row["cert"].partner_skilling,
                    row["cert"].exam_retiring,
                ]
                for row in selected
            ]
        return csv_response(request.user, f"certifications-{export}", headers, values)
    return render(
        request,
        "career/renewals.html",
        {
            "title": "Certifications & renewals",
            **data,
            "filters": filters,
            "scope_form": scope_form,
            "today": today,
            "data_as_of": timezone.now(),
        },
    )
