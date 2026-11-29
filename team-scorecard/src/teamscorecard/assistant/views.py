from datetime import date

from django import forms
from django.conf import settings
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .tools import Tools


class MessageForm(forms.Form):
    message = forms.CharField(max_length=2000, widget=forms.Textarea(attrs={"rows": 3}))


@require_http_methods(["GET", "POST"])
def assistant(request):
    if not settings.ASSISTANT_ENABLED:
        raise Http404
    form = MessageForm(request.POST or None)
    result = preview = signed_preview = None
    status = 200
    if request.method == "POST":
        from teamscorecard.core.limits import allow

        if not allow("assistant:" + str(request.user.pk), 30, 3600):
            return HttpResponse("Assistant rate limit reached. Try again later.", status=429)
        tools = Tools(request.user)
        if request.POST.get("confirm"):
            try:
                payload = signing.loads(request.POST["confirm"], salt="assistant-preview", max_age=600)
            except signing.BadSignature:
                return HttpResponse("This preview expired. Preview your day again.", status=400)
            if payload["user"] != str(request.user.pk):
                return HttpResponse("This preview belongs to another account.", status=403)
            if type(payload.get("version")) is not int:
                return HttpResponse("Preview your day again to get a current version.", status=400)
            try:
                tools.save_day_as_draft(
                    date.fromisoformat(payload["date"]), payload["entries"], payload["version"]
                )
            except ValidationError as error:
                form.add_error(None, error)
            except PermissionDenied as error:
                form.add_error(None, str(error))
                status = 403
            else:
                return redirect("/my/log?date=" + payload["date"])
        elif form.is_valid():
            text = form.cleaned_data["message"]
            query = text.casefold()
            try:
                if "away" in query:
                    result = tools.who_is_away("this_week" if "this week" in query else "next_week")
                elif "readiness" in query or "close" in query:
                    result = tools.my_readiness()
                elif "scorecard" in query or "how am i" in query:
                    result = tools.my_scorecard()
                elif "my week" in query or "this week" in query:
                    result = tools.my_week()
                else:
                    preview = tools.preview_day_log(text)
                    signed_preview = signing.dumps(
                        {"user": str(request.user.pk), **preview}, salt="assistant-preview"
                    )
            except ValidationError as error:
                form.add_error(None, error)
    return render(
        request,
        "assistant.html",
        {
            "title": "ScoreCard Assistant",
            "form": form,
            "result": result,
            "preview": preview,
            "signed_preview": signed_preview,
        },
        status=status,
    )
