import hashlib
import ipaddress
import json
import logging
import secrets
import smtplib
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone
from pywebpush import WebPushException, webpush
from requests import PreparedRequest, RequestException, Response, Session

from .models import Delivery, Notification, PushSubscription, ReminderLog

SUPPORTIVE = (
    "Use these numbers to start supportive conversations - never as the only basis for performance decisions."
)


def smtp_configuration_id():
    config = {
        "host": settings.EMAIL_HOST,
        "port": settings.EMAIL_PORT,
        "tls": settings.EMAIL_USE_TLS,
        "ssl": settings.EMAIL_USE_SSL,
        "sender": settings.DEFAULT_FROM_EMAIL,
        "username": settings.EMAIL_HOST_USER,
        "backend": settings.EMAIL_BACKEND,
    }
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


def safe_endpoint(url):
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as error:
        raise ValidationError("Invalid push destination URL.") from error
    if (
        parsed.scheme != "https"
        or parsed.hostname not in settings.OUTBOUND_HOSTS
        or parsed.username
        or parsed.password
        or port not in {None, 443}
        or parsed.fragment
    ):
        raise ValidationError("This outbound host has not been approved by the operator.")
    try:
        ipaddress.ip_address(parsed.hostname)
    except ValueError:
        if parsed.hostname == "localhost" or parsed.hostname.endswith((".localhost", ".local")):
            raise ValidationError("Local push destinations are forbidden.") from None
    else:
        raise ValidationError("Push destinations must be approved public service hostnames.")
    return url


class PushSession(Session):
    def send(self, request: PreparedRequest, **kwargs) -> Response:
        if request.url is None:
            raise ValidationError("A push URL is required.")
        safe_endpoint(request.url)
        kwargs["allow_redirects"] = False
        return super().send(request, **kwargs)


def email_message(user, title, body, link, team="", manager=False, cc=(), content=None):
    content = content or {}
    context = {
        "title": title,
        "body": body,
        "link": settings.APP_BASE_URL + link,
        "team": content.get("team") or team or "Administration",
        "sections": content.get("sections", []),
        "links": [
            {"label": item["label"], "url": settings.APP_BASE_URL + item["path"]}
            for item in content.get("links", [])
        ],
        "settings_link": settings.APP_BASE_URL + "/my/settings",
        "supportive": SUPPORTIVE if manager else "",
    }
    message = EmailMultiAlternatives(
        title,
        render_to_string("email/notification.txt", context),
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        cc=list(cc),
    )
    message.attach_alternative(render_to_string("email/notification.html", context), "text/html")
    message.send(fail_silently=False)


def push_message(user, title, body, link):
    subscriptions = list(PushSubscription.objects.filter(user=user))
    if not subscriptions or not settings.VAPID_PRIVATE_KEY:
        return False
    success = False
    for subscription in subscriptions:
        try:
            safe_endpoint(subscription.endpoint)
            with PushSession() as session:
                webpush(
                    {
                        "endpoint": subscription.endpoint,
                        "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
                    },
                    data=json.dumps({"title": title, "body": body[:160], "link": link}),
                    vapid_private_key=settings.VAPID_PRIVATE_KEY,
                    vapid_claims={"sub": settings.VAPID_SUBJECT},
                    requests_session=session,
                    timeout=15,
                )
        except (WebPushException, ValidationError, RequestException):
            subscription.failures += 1
            subscription.save(update_fields=["failures"])
        else:
            subscription.last_success_at = timezone.now()
            subscription.save(update_fields=["last_success_at"])
            success = True
    return success


def notify(
    user,
    kind,
    title,
    body,
    link,
    engineer=None,
    channel="email",
    manager=False,
    cc=(),
    business_date=None,
    *,
    content=None,
):
    if user is None or not user.is_active:
        return {"result": "skipped", "reason": "No active linked account"}
    if not link.startswith("/") or link.startswith("//"):
        raise ValidationError("Notification links must be relative.")
    content = content or {}
    if len(json.dumps(content)) > 200000:
        raise ValidationError("Notification table content exceeds the supported size.")
    if any(
        not item["path"].startswith("/") or item["path"].startswith("//") for item in content.get("links", [])
    ):
        raise ValidationError("Notification links must be relative.")
    today = business_date or timezone.now().date()
    identity = f"{kind}:{user.pk}:{today}:{engineer.pk if engineer else title}"
    if kind not in {"N1", "N2", "N3", "N4", "N6", "N7", "N8"}:
        identity += ":" + secrets.token_hex(16)
    key = hashlib.sha256(identity.encode()).hexdigest()
    with transaction.atomic():
        existing = Delivery.objects.filter(key=key).first()
        if existing:
            return {"result": existing.status, "reason": "Notification already queued"}
        notification = Notification.objects.create(
            user=user, kind=kind, title=title, body=body, link=link, content=content
        )
        delivery, created = Delivery.objects.get_or_create(
            key=key,
            defaults={
                "notification": notification,
                "engineer": engineer,
                "business_date": today,
                "channel": channel,
                "manager": manager,
                "cc": list(cc),
            },
        )
        if not created:
            notification.delete()
        else:
            from .tasks import deliver

            transaction.on_commit(lambda: deliver.defer(delivery_id=str(delivery.pk)))
    return {"result": "queued"}


def deliver_intent(delivery_id):
    failure = None
    with transaction.atomic():
        delivery = (
            Delivery.objects.select_for_update(of=("self",))
            .select_related("notification__user", "engineer__team")
            .get(pk=delivery_id)
        )
        if delivery.status == "sent":
            return
        message = delivery.notification
        user, engineer = message.user, delivery.engineer
        delivery.attempts += 1
        reminder_type = {
            "N1": "daily",
            "N2": "catch_up",
            "N3": "weekly",
            "N4": "weekly",
            "N5": "leave_decision",
            "N6": "skills_review",
            "N7": "schedule",
            "N8": "escalation",
        }.get(message.kind, message.kind)

        def log(channel, result):
            if engineer:
                ReminderLog.objects.update_or_create(
                    notification=message,
                    channel=channel,
                    defaults={
                        "engineer": engineer,
                        "date": delivery.business_date,
                        "reminder_type": reminder_type,
                        "result": result,
                        "sent_at": timezone.now() if result == "sent" else None,
                    },
                )

        push_ok = ReminderLog.objects.filter(notification=message, channel="push", result="sent").exists()
        if delivery.channel in {"push", "push_email"} and not push_ok:
            push_ok = push_message(user, message.title, message.body, message.link)
            log("push", "sent" if push_ok else "failed")
        try:
            if "email" in delivery.channel or not push_ok:
                email_message(
                    user,
                    message.title,
                    message.body,
                    message.link,
                    engineer.team.name if engineer else "",
                    delivery.manager,
                    delivery.cc,
                    message.content,
                )
                log("email", "sent")
        except (smtplib.SMTPException, OSError):
            log("email", "failed")
            delivery.status = "failed" if delivery.attempts >= 4 else "retry"
            delivery.last_error = "SMTP delivery failed. Retry pending or operator action required."
            failure = True
            logging.getLogger("teamscorecard.notify").error(
                "notification_delivery_failed",
                extra={"delivery_id": str(delivery.pk), "attempts": delivery.attempts},
            )
        else:
            delivery.status, delivery.last_error = "sent", ""
        delivery.save()
    if failure:
        raise smtplib.SMTPException("Notification delivery failed; consult the delivery record.") from None
