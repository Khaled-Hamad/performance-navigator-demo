from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q

from teamscorecard.core.models import Record
from teamscorecard.org.models import PersonalQuerySet


class Notification(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    kind = models.CharField(max_length=30)
    title = models.CharField(max_length=240)
    body = models.TextField(max_length=20000)
    content = models.JSONField(default=dict, blank=True)
    link = models.CharField(max_length=500)
    read_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["user", "read_at"])]


class PushSubscription(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    endpoint = models.URLField(max_length=2000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    user_agent = models.CharField(max_length=300, blank=True)
    last_success_at = models.DateTimeField(null=True)
    failures = models.PositiveIntegerField(default=0)


class ChatIdentity(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    provider = models.CharField(max_length=20)
    external_user_id = models.CharField(max_length=100)
    verified_at = models.DateTimeField(null=True)


class ReminderLog(Record):
    engineer = models.ForeignKey("org.Engineer", on_delete=models.CASCADE)
    date = models.DateField(db_index=True)
    reminder_type = models.CharField(max_length=30)
    channel = models.CharField(max_length=20)
    sent_at = models.DateTimeField(null=True)
    result = models.CharField(max_length=10)
    detail = models.CharField(max_length=200, blank=True)
    notification = models.ForeignKey(Notification, null=True, on_delete=models.SET_NULL)
    objects = PersonalQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["engineer", "date", "channel"],
                condition=Q(reminder_type="daily"),
                name="daily_reminder_once_channel",
            ),
            models.UniqueConstraint(fields=["notification", "channel"], name="notification_channel_unique"),
        ]


class Delivery(Record):
    key = models.CharField(max_length=64, unique=True)
    notification = models.OneToOneField(Notification, on_delete=models.CASCADE)
    engineer = models.ForeignKey("org.Engineer", null=True, on_delete=models.SET_NULL)
    business_date = models.DateField()
    channel = models.CharField(max_length=20)
    manager = models.BooleanField(default=False)
    cc = ArrayField(models.EmailField(), default=list)
    status = models.CharField(max_length=12, default="queued")
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=200, blank=True)
