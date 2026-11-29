from django.db.models import F
from django.utils import timezone

from teamscorecard.rules import ENGINE_VERSION
from teamscorecard.rules.calendar import week_end
from teamscorecard.rules.repository import Repository

from .models import WeeklyScorecard


def snapshot(engineers, start, now=None):
    end = week_end(start)
    repo = Repository(engineers, start, end, now)
    result = []
    for engineer in repo.people:
        score = repo.score(engineer.pk)
        defaults = {
            **score.totals,
            "week_end": end,
            "kpi_detail": score.payload()["detail"],
            "overall_status": score.overall_status or "",
            "engine_version": ENGINE_VERSION,
            "computed_at": now or timezone.now(),
        }
        row, _ = WeeklyScorecard.objects.update_or_create(
            engineer=engineer,
            week_start=start,
            defaults={**defaults, "version": F("version") + 1},
            create_defaults=defaults,
        )
        row.refresh_from_db(fields=["version"])
        result.append(row)
    return result
