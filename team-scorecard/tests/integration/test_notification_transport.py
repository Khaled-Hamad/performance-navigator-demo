import smtplib

import pytest
from django.core.exceptions import ValidationError
from pywebpush import WebPushException
from requests import PreparedRequest, Response

from teamscorecard.notify.models import Delivery, Notification, PushSubscription, ReminderLog
from teamscorecard.notify.services import PushSession, deliver_intent, notify, push_message, safe_endpoint

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://push.example.com/a",
        "https://unapproved.example.com/a",
        "https://name:password@push.example.com/a",
        "https://push.example.com:8443/a",
        "https://push.example.com/a#fragment",
        "https://127.0.0.1/a",
        "https://localhost/a",
        "https://service.local/a",
        "https://service.localhost/a",
        "https://push.example.com:invalid/a",
        "https://[broken",
    ],
)
def test_push_destinations_fail_closed(settings, endpoint):
    settings.OUTBOUND_HOSTS = [
        "push.example.com",
        "127.0.0.1",
        "localhost",
        "service.local",
        "service.localhost",
    ]
    with pytest.raises(ValidationError):
        safe_endpoint(endpoint)


def test_push_no_redirect_success_and_failure_records(actors, settings, monkeypatch):
    settings.OUTBOUND_HOSTS = ["push.example.com"]
    settings.VAPID_PRIVATE_KEY = "fixture-only"
    assert not push_message(actors["engineer"], "Test", "Body", "/my")
    subscription = PushSubscription.objects.create(
        user=actors["engineer"], endpoint="https://push.example.com/a", p256dh="fixture", auth="fixture"
    )
    with PushSession() as session:
        with pytest.raises(ValidationError):
            session.send(PreparedRequest())
        prepared = PreparedRequest()
        prepared.prepare(method="POST", url=subscription.endpoint)
        seen = {}

        def send(self, request, **kwargs):
            seen.update(kwargs)
            response = Response()
            response.status_code = 201
            return response

        monkeypatch.setattr("requests.Session.send", send)
        assert session.send(prepared, allow_redirects=True).status_code == 201
        assert seen["allow_redirects"] is False
    monkeypatch.setattr("teamscorecard.notify.services.webpush", lambda *args, **kwargs: None)
    assert push_message(actors["engineer"], "Test", "Body", "/my")
    subscription.refresh_from_db()
    assert subscription.last_success_at

    def fail(*args, **kwargs):
        raise WebPushException("Fixture failure")

    monkeypatch.setattr("teamscorecard.notify.services.webpush", fail)
    assert not push_message(actors["engineer"], "Test", "Body", "/my")
    subscription.refresh_from_db()
    assert subscription.failures == 1
    settings.VAPID_PRIVATE_KEY = ""
    assert not push_message(actors["engineer"], "Test", "Body", "/my")


def test_notification_content_guard_transport_retry_and_privacy(actors, monkeypatch):
    user, engineer = actors["engineer"], actors["employee"]
    assert notify(None, "N1", "Title", "Body", "/my")["result"] == "skipped"
    user.is_active = False
    assert notify(user, "N1", "Title", "Body", "/my")["result"] == "skipped"
    user.is_active = True
    for link in ("//other.example.com", "https://other.example.com"):
        with pytest.raises(ValidationError):
            notify(user, "N1", "Title", "Body", link)
    with pytest.raises(ValidationError):
        notify(
            user,
            "N1",
            "Title",
            "Body",
            "/my",
            content={"links": [{"label": "Unsafe", "path": "//other.example.com"}]},
        )
    with pytest.raises(ValidationError):
        notify(user, "N1", "Title", "Body", "/my", content={"team": "x" * 200001})
    monkeypatch.setattr("teamscorecard.notify.services.push_message", lambda *args: True)
    monkeypatch.setattr(
        "teamscorecard.notify.services.email_message",
        lambda *args: pytest.fail("Push-only success must not email"),
    )
    notify(user, "N1", "Title", "Body", "/my", engineer, "push")
    delivery = Delivery.objects.get()
    deliver_intent(delivery.pk)
    deliver_intent(delivery.pk)
    assert ReminderLog.objects.get(channel="push").result == "sent"
    notify(user, "N6", "Title", "Body", "/my", engineer, "push_email")
    delivery = Delivery.objects.exclude(pk=delivery.pk).get()

    def smtp_failure(*args, **kwargs):
        raise smtplib.SMTPException("private-recipient@example.com")

    monkeypatch.setattr("teamscorecard.notify.services.email_message", smtp_failure)
    for attempt in range(1, 5):
        with pytest.raises(smtplib.SMTPException) as error:
            deliver_intent(delivery.pk)
        assert "private-recipient" not in str(error.value)
        delivery.refresh_from_db()
        assert delivery.attempts == attempt
        assert delivery.status == ("failed" if attempt == 4 else "retry")
    assert ReminderLog.objects.get(notification=delivery.notification, channel="email").result == "failed"
    assert Notification.objects.count() == 2
