import json

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from teamscorecard.accounts.models import SecurityEvent
from teamscorecard.accounts.services import revoke_sessions
from teamscorecard.career.models import Certification, PromotionEvidence
from teamscorecard.core.exports import BoundedExportResponse
from teamscorecard.daylog.models import DailyLog, TimeEntry
from teamscorecard.notify.models import PushSubscription
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from teamscorecard.scorecards.models import CoachingNote, QualityScore, WeeklyScorecard
from teamscorecard.skills.models import SkillRating

from .views import own_engineer


@require_http_methods(["GET", "POST"])
def settings_page(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "signout_all":
            revoke_sessions(request.user)
            logout(request)
            return redirect("/accounts/login/")
        if action == "delete_push":
            PushSubscription.objects.filter(user=request.user).delete()
            messages.success(request, "Push disabled for your subscriptions.")
            return redirect("/my/settings")
        return HttpResponse("Unknown settings action.", status=400)
    return render(request, "settings.html", {"title": "My settings", "push_key": settings.VAPID_PUBLIC_KEY})


@require_http_methods(["POST"])
def push_subscription(request):
    class SubscriptionForm(forms.Form):
        endpoint = forms.URLField(max_length=2000, assume_scheme="https")
        p256dh = forms.CharField(max_length=200, min_length=16)
        auth = forms.CharField(max_length=100, min_length=16)

    form = SubscriptionForm(request.POST)
    if not form.is_valid():
        return HttpResponse("A valid subscription is required.", status=400)
    from teamscorecard.notify.services import safe_endpoint

    try:
        safe_endpoint(form.cleaned_data["endpoint"])
    except ValidationError:
        return HttpResponse("Push provider is not on the operator's outbound allowlist.", status=400)
    row = PushSubscription.objects.filter(endpoint=form.cleaned_data["endpoint"]).first()
    if row and row.user_id != request.user.pk:
        raise PermissionDenied("This subscription belongs to another account.")
    PushSubscription.objects.update_or_create(
        endpoint=form.cleaned_data["endpoint"],
        defaults={
            "user": request.user,
            "p256dh": form.cleaned_data["p256dh"],
            "auth": form.cleaned_data["auth"],
        },
    )
    return HttpResponse("Push enabled for this device.")


@require_http_methods(["POST"])
def data_export(request):
    engineer = own_engineer(request)
    export = {}
    for model in (
        DailyLog,
        TimeEntry,
        ScheduleDay,
        LeaveRequest,
        SkillRating,
        WeeklyScorecard,
        QualityScore,
        Certification,
        PromotionEvidence,
    ):
        export[model._meta.model_name] = model.objects.filter(engineer=engineer).values()
    export["shared_coaching"] = CoachingNote.objects.filter(
        engineer=engineer, shared_with_engineer=True
    ).values("date", "title", "summary", "agreed_actions")
    SecurityEvent.objects.create(
        user=request.user, event="subject_access_export", detail={"engineer_id": str(engineer.pk)}
    )
    encoder = DjangoJSONEncoder()

    def content():
        yield "{"
        for position, (name, rows) in enumerate(export.items()):
            yield ("," if position else "") + json.dumps(name) + ":["
            for index, row in enumerate(rows.iterator(chunk_size=128)):
                yield ("," if index else "") + encoder.encode(row)
            yield "]"
        yield "}"

    response = BoundedExportResponse(content(), content_type="application/json")
    response["Content-Disposition"] = 'attachment; filename="my-scorecard-data.json"'
    return response
