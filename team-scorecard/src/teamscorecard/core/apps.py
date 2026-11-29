import uuid

from django.apps import AppConfig, apps
from django.db.models.signals import post_delete, post_save
from django.template.loader import get_template


def invalidate_analytics(sender, instance, using, **kwargs):
    from .defaults import DEFAULTS
    from .models import DataRevision

    if sender._meta.label_lower == "core.appsetting" and instance.key not in DEFAULTS:
        return
    DataRevision.objects.using(using).filter(pk=1).update(token=uuid.uuid4())


class CoreConfig(AppConfig):
    name = "teamscorecard.core"

    def ready(self):
        # Compile static template source at startup; never render or cache request content here.
        for template in (
            "base.html",
            "components/identity.html",
            "components/nav_groups.html",
            "components/nav_icon.html",
            "myday/home.html",
            "analytics/report.html",
        ):
            get_template(template)

        labels = (
            "core.AppSetting",
            "org.Engineer",
            "org.SupportTeam",
            "org.KpiTarget",
            "org.PublicHoliday",
            "org.WorkCategory",
            "daylog.DailyLog",
            "daylog.TimeEntry",
            "schedule.ScheduleDay",
            "scorecards.QualityScore",
            "notify.ReminderLog",
            "org.JobRole",
            "org.Workload",
        )
        for label in labels:
            model = apps.get_model(label)
            for signal in (post_save, post_delete):
                signal.connect(invalidate_analytics, sender=model, dispatch_uid=f"analytics:{label}:{signal}")
