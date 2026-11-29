from django.conf import settings
from django.db import models

from teamscorecard.core.models import Record


class AssistantAction(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    action = models.CharField(max_length=30)
    at = models.DateTimeField(auto_now_add=True)
    outcome = models.CharField(max_length=30)
