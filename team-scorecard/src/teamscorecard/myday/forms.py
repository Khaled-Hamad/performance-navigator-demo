from django import forms
from django.forms import formset_factory

from teamscorecard.core.defaults import setting
from teamscorecard.daylog.services import COUNTERS
from teamscorecard.org.models import WorkCategory, Workload
from teamscorecard.rules.display import label
from teamscorecard.rules.workforce import leave_range_allowed


class DayForm(forms.Form):
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    version = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    highlights = forms.CharField(max_length=2000, required=False, widget=forms.Textarea(attrs={"rows": 3}))
    blockers = forms.CharField(max_length=2000, required=False, widget=forms.Textarea(attrs={"rows": 3}))


for field in COUNTERS:
    DayForm.base_fields[field] = forms.IntegerField(
        min_value=0,
        max_value=100000,
        initial=0,
        label=label(field),
        widget=forms.NumberInput(attrs={"data-stepper": "1"}),
    )


class EntryForm(forms.Form):
    category = forms.ModelChoiceField(queryset=WorkCategory.objects.filter(is_active=True))
    hours = forms.DecimalField(
        min_value=0,
        max_value=16,
        decimal_places=3,
        initial=0,
        widget=forms.NumberInput(attrs={"step": "0.25", "class": "hours-input", "data-stepper": "0.25"}),
    )
    case_number = forms.CharField(max_length=30, required=False, label="Case number only")
    severity = forms.ChoiceField(
        choices=[("", "No severity"), ("sev_a", "Sev A"), ("sev_b", "Sev B"), ("sev_c", "Sev C")],
        required=False,
    )
    workload = forms.ModelChoiceField(queryset=Workload.objects.filter(is_active=True), required=False)
    notes = forms.CharField(max_length=400, required=False)
    DELETE = forms.BooleanField(required=False, label="Remove line")


EntryFormSet = formset_factory(EntryForm, extra=0, max_num=100, validate_max=True, absolute_max=100)


class LeaveDatesForm(forms.Form):
    start_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    end_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    def clean(self):
        data = super().clean()
        if (
            data
            and data.get("start_date")
            and data.get("end_date")
            and not leave_range_allowed(data["start_date"], data["end_date"], setting("LEAVE_AHEAD_DAYS"))
        ):
            raise forms.ValidationError("Choose an ordered date range within the leave request limit.")
        return data


class LeaveForm(LeaveDatesForm):
    leave_type = forms.ChoiceField(
        choices=[
            ("annual", "Annual"),
            ("sick", "Sick"),
            ("casual", "Casual / emergency"),
            ("comp_off", "Comp off"),
            ("training", "Training / conference"),
            ("other", "Other"),
        ],
        widget=forms.RadioSelect,
        initial="annual",
    )
    field_order = ["leave_type", "start_date", "end_date"]


class PeriodForm(forms.Form):
    mode = forms.ChoiceField(choices=[("week", "Week"), ("month", "Month")], required=False)
    date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))


class DecisionForm(forms.Form):
    action = forms.ChoiceField(
        choices=[(v, v.capitalize()) for v in ("approve", "return", "reopen", "reject", "cancel")]
    )
    version = forms.IntegerField(min_value=1)
    comment = forms.CharField(max_length=400, required=False, widget=forms.Textarea(attrs={"rows": 3}))
