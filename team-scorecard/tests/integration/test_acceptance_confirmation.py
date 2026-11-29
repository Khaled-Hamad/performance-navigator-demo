from datetime import date

import pytest

from scripts.release_gates import record_success
from teamscorecard.console.admin_views import readiness_checks
from teamscorecard.core.models import AppSetting
from teamscorecard.notify.models import Delivery, Notification
from teamscorecard.notify.services import smtp_configuration_id

pytestmark = pytest.mark.django_db


def test_ci_readiness_requires_the_successfully_checked_current_image_set(settings):
    images = {
        key: "registry/image@sha256:" + str(index) * 64
        for index, key in enumerate(("TSC_IMAGE", "TSC_POSTGRES_IMAGE", "CADDY_IMAGE"), 1)
    }
    settings.DEPLOYED_IMAGES = images
    name = "Full CI acceptance evidence recorded"
    AppSetting.objects.create(key="release_ci_verified", value=True)
    assert dict(readiness_checks())[name] is False
    record_success({"images": images})
    assert dict(readiness_checks())[name] is True
    settings.DEPLOYED_IMAGES = {**images, "TSC_POSTGRES_IMAGE": "different"}
    assert dict(readiness_checks())[name] is False


def test_inbox_confirmation_is_scoped_delivered_explicit_and_configuration_bound(
    actors, signed_client, settings
):
    settings.EMAIL_HOST = "smtp.example.com"
    client = signed_client(actors["ops"])
    fingerprint = smtp_configuration_id()
    test = Notification.objects.create(
        user=actors["ops"],
        kind="Test",
        title="Team ScoreCard channel test",
        body="Test",
        link="/my/settings",
        content={"smtp_configuration": fingerprint},
    )
    delivery = Delivery.objects.create(
        key="fixture-delivery",
        notification=test,
        business_date=date.today(),
        channel="email",
        status="queued",
    )
    data = {"action": "confirm", "notification": test.pk, "received": "on"}
    assert client.post("/console/admin/channels", data, secure=True).status_code == 400
    assert not AppSetting.objects.filter(key="email_test_verified").exists()
    delivery.status = "sent"
    delivery.save()
    assert client.post("/console/admin/channels", {**data, "received": ""}, secure=True).status_code == 400
    assert (
        signed_client(actors["manager"]).post("/console/admin/channels", data, secure=True).status_code == 403
    )
    assert (
        signed_client(actors["ops"], reauth=False)
        .post("/console/admin/channels", data, secure=True)
        .status_code
        == 403
    )
    assert client.post("/console/admin/channels", data, secure=True).status_code == 302
    row = AppSetting.objects.get(key="email_test_verified")
    assert row.value["notification"] == str(test.pk)
    assert dict(readiness_checks())["Channel test verified"] is True
    settings.EMAIL_HOST = "changed-smtp.example.com"
    assert dict(readiness_checks())["Channel test verified"] is False
    assert client.post("/console/admin/channels", data, secure=True).status_code == 400


def test_other_ops_test_is_not_available_for_receipt_confirmation(actors, signed_client, settings):
    settings.EMAIL_HOST = "smtp.example.com"
    notice = Notification.objects.create(
        user=actors["manager"],
        kind="Test",
        title="Team ScoreCard channel test",
        body="Test",
        link="/my/settings",
        content={"smtp_configuration": smtp_configuration_id()},
    )
    Delivery.objects.create(
        key="another-test",
        notification=notice,
        channel="email",
        status="sent",
        business_date=date.today(),
    )
    response = signed_client(actors["ops"]).post(
        "/console/admin/channels",
        {"action": "confirm", "notification": notice.pk, "received": "on"},
        secure=True,
    )
    assert response.status_code == 400
    assert not AppSetting.objects.filter(key="email_test_verified").exists()
