from django import forms
from django.core.exceptions import ValidationError
from django.db import models
from django.http import Http404
from django.shortcuts import get_object_or_404


def secure_formfield(field, **kwargs):
    if isinstance(field, models.URLField):
        kwargs.setdefault("assume_scheme", "https")
    return field.formfield(**kwargs)


def uuid_record(queryset, value, **scope):
    try:
        identity = forms.UUIDField().clean(value)
    except ValidationError:
        raise Http404("Record not found.") from None
    return get_object_or_404(queryset, pk=identity, **scope)
