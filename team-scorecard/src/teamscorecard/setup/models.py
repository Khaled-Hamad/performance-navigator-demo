from django.db import models

from teamscorecard.core.models import Record


class ImportBatch(Record):
    kind = models.CharField(max_length=30)
    file_name = models.CharField(max_length=180)
    rows_ok = models.PositiveIntegerField(default=0)
    rows_failed = models.PositiveIntegerField(default=0)
    errors = models.JSONField(default=list)
    payload = models.JSONField(default=list)
    state = models.CharField(max_length=12, default="preview")
