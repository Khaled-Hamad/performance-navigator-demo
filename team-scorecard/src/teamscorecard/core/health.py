from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_GET

from teamscorecard.rules.calendar import instant_offset

from .models import AppSetting


@require_GET
def health(request):
    return HttpResponse(status=204)


@require_GET
def ready(request):
    from django.db import DatabaseError

    try:
        executor = MigrationExecutor(connection)
        pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
        heartbeat = AppSetting.objects.filter(key="worker_heartbeat").values_list("value", flat=True).first()
        from datetime import datetime

        healthy = (
            not pending
            and heartbeat
            and datetime.fromisoformat(heartbeat) > instant_offset(timezone.now(), minutes=-15)
        )
    except DatabaseError:
        healthy = False
    return HttpResponse(status=204 if healthy else 503)
