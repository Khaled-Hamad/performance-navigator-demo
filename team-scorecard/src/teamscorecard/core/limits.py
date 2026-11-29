import hashlib
import time

from django.db import transaction

from .models import RequestLimit


def allow(key, maximum, seconds):
    digest = hashlib.sha256(key.encode()).hexdigest()
    slot = int(time.time()) // seconds
    with transaction.atomic():
        row, _ = RequestLimit.objects.get_or_create(key=digest, slot=slot)
        row = RequestLimit.objects.select_for_update().get(pk=row.pk)
        if row.count >= maximum:
            return False
        row.count += 1
        row.save(update_fields=["count"])
    return True
