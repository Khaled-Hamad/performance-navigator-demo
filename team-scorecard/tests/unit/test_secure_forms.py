import warnings

import pytest
from django import forms

from teamscorecard.career.models import Certification, PromotionEvidence
from teamscorecard.core.forms import secure_formfield


@pytest.mark.parametrize(("model", "field"), [(Certification, "credential_url"), (PromotionEvidence, "link")])
def test_url_forms_explicitly_default_to_https_without_transition_warning(model, field):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        form_class = forms.modelform_factory(model, fields=[field], formfield_callback=secure_formfield)
        form = form_class({field: "example.com/fixture"})
        assert form.is_valid()
    assert form.cleaned_data[field] == "https://example.com/fixture"
    assert not form_class({field: "http://example.com/fixture"}).is_valid()
