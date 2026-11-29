from django import forms
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .services import accept_invitation


class AcceptForm(forms.Form):
    display_name = forms.CharField(max_length=180)
    password = forms.CharField(min_length=12, widget=forms.PasswordInput)


@require_http_methods(["GET", "POST"])
def accept(request, token):
    from teamscorecard.core.limits import allow

    if not allow("invite:" + request.META.get("REMOTE_ADDR", ""), 30, 600):
        return HttpResponse("Too many invitation requests. Try again later.", status=429)
    form = AcceptForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            accept_invitation(token, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            return redirect("/accounts/login/")
    return render(
        request,
        "form.html",
        {"title": "Accept your invitation", "form": form, "submit_label": "Create account"},
    )
