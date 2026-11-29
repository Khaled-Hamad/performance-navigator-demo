import csv
import io

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from teamscorecard.console.admin_views import reauthentication_required
from teamscorecard.core.forms import uuid_record

from .imports import COLUMNS, apply, preview
from .models import ImportBatch


@require_http_methods(["GET", "POST"])
def imports(request):
    reauthentication_required(request)

    class UploadForm(forms.Form):
        kind = forms.ChoiceField(choices=[(kind, kind.title()) for kind in COLUMNS])
        file = forms.FileField()

    kind = request.GET.get("kind", "engineers")
    if kind not in COLUMNS:
        return HttpResponse("Unknown import type.", status=400)
    uploading = request.method == "POST" and not request.POST.get("confirm")
    form = UploadForm(
        request.POST if uploading else None, request.FILES if uploading else None, initial={"kind": kind}
    )
    if request.GET.get("template") in COLUMNS:
        content = io.StringIO()
        csv.writer(content).writerow(COLUMNS[request.GET["template"]])
        response = HttpResponse(content.getvalue(), content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="import-template.csv"'
        return response
    batch = None
    if request.method == "POST":
        if request.POST.get("confirm"):
            batch = uuid_record(ImportBatch, request.POST["confirm"], created_by=request.user)
            form.initial["kind"] = batch.kind
            try:
                override = forms.BooleanField(required=False).clean(
                    request.POST.get("confirm_leave_override")
                )
                apply(request.user, batch.pk, confirm_leave_override=override)
            except ValidationError as error:
                messages.error(request, "; ".join(error.messages))
            else:
                messages.success(request, f"Imported {batch.rows_ok} rows.")
                return redirect("/console/admin/imports")
        elif form.is_valid():
            upload = form.cleaned_data["file"]
            try:
                text = upload.read(2 * 1024 * 1024 + 1).decode("utf-8-sig")
                batch = preview(request.user, form.cleaned_data["kind"], text, upload.name)
            except UnicodeDecodeError:
                form.add_error("file", "Upload a UTF-8 CSV.")
            except ValidationError as error:
                form.add_error(None, error)
    return render(
        request,
        "admin/imports.html",
        {
            "title": "Imports & exports",
            "form": form,
            "batch": batch,
            "kinds": COLUMNS,
            "preview_columns": COLUMNS[batch.kind] if batch else (),
            "preview_rows": [
                {
                    "number": item["row"],
                    "values": [item["values"].get(field, "") for field in COLUMNS[batch.kind]],
                    "leave_override": item.get("leave_override", False),
                }
                for item in batch.payload[:50]
            ]
            if batch
            else [],
            "leave_overrides": sum(item.get("leave_override", False) for item in batch.payload)
            if batch
            else 0,
            "history": ImportBatch.objects.order_by("-created_at")[:30],
        },
    )
