from datetime import datetime

import pgtrigger
from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.apps import apps
from django.conf import settings
from django.core.mail import send_mail
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from teamscorecard.accounts.models import ApiToken, Invitation, SecurityEvent
from teamscorecard.accounts.services import revoke_sessions
from teamscorecard.assistant.models import AssistantAction
from teamscorecard.career.models import Certification, PromotionEvidence
from teamscorecard.core.defaults import setting
from teamscorecard.core.models import AppSetting, RequestLimit
from teamscorecard.daylog.models import DailyLog, TimeEntry
from teamscorecard.jobs.models import JobRun
from teamscorecard.notify.models import Notification, PushSubscription, ReminderLog
from teamscorecard.org.models import Engineer
from teamscorecard.rules.calendar import instant_offset
from teamscorecard.rules.jobs import backup_overdue
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from teamscorecard.scorecards.models import CoachingNote, QualityScore, WeeklyScorecard
from teamscorecard.skills.models import SkillRating

PERSONAL_HISTORY = (
    "org.EngineerEvent",
    "daylog.DailyLogEvent",
    "daylog.TimeEntryEvent",
    "schedule.ScheduleDayEvent",
    "schedule.LeaveRequestEvent",
    "scorecards.QualityScoreEvent",
    "scorecards.CoachingNoteEvent",
    "skills.SkillRatingEvent",
    "career.CertificationEvent",
    "career.PromotionEvidenceEvent",
)


@transaction.atomic
def purge():
    from django.core.management import call_command

    now = timezone.now()
    LeaveRequest.objects.filter(
        status="requested", approval_state="pending", approval_expires_at__lt=now
    ).update(approval_state="expired")
    call_command("clearsessions")
    Invitation.objects.filter(expires_at__lt=now).delete()
    for model, key in (
        (Notification, "RETENTION_NOTIFICATIONS_DAYS"),
        (ReminderLog, "RETENTION_REMINDERS_DAYS"),
        (JobRun, "RETENTION_JOB_RUNS_DAYS"),
        (AssistantAction, "RETENTION_ASSISTANT_DAYS"),
    ):
        model._default_manager.filter(created_at__lt=instant_offset(now, -setting(key))).delete()
    with pgtrigger.ignore("accounts.SecurityEvent:append_only"):
        SecurityEvent.objects.filter(at__lt=instant_offset(now, -setting("RETENTION_SECURITY_DAYS"))).delete()
    history_cutoff = instant_offset(now, -setting("RETENTION_PERFORMANCE_DAYS"))
    cutoff = history_cutoff.date()
    TimeEntry.objects.filter(entry_date__lt=cutoff).delete()
    DailyLog.objects.filter(log_date__lt=cutoff).delete()
    WeeklyScorecard.objects.filter(week_end__lt=cutoff).delete()
    QualityScore.objects.filter(month__lt=cutoff).delete()
    for name, field in (
        ("daylog.DailyLogEvent", "log_date"),
        ("daylog.TimeEntryEvent", "entry_date"),
        ("scorecards.QualityScoreEvent", "month"),
    ):
        apps.get_model(name).objects.filter(**{field + "__lt": cutoff}).delete()
    former_engineers = Engineer.objects.filter(left_on__lt=cutoff).values("pk")
    for personal_model in (
        TimeEntry,
        DailyLog,
        WeeklyScorecard,
        QualityScore,
        CoachingNote,
        SkillRating,
        Certification,
        PromotionEvidence,
        ScheduleDay,
        LeaveRequest,
    ):
        personal_model.objects.filter(engineer_id__in=former_engineers).delete()
    for name in PERSONAL_HISTORY:
        history = apps.get_model(name)
        relation = "pgh_obj_id" if name == "org.EngineerEvent" else "engineer_id"
        history.objects.filter(
            Q(pgh_created_at__lt=history_cutoff) | Q(**{relation + "__in": former_engineers})
        ).delete()
    anonymised = 0
    for engineer in (
        Engineer.objects.select_for_update().filter(left_on__lt=cutoff).exclude(email__isnull=True)
    ):
        name = f"Former engineer #{engineer.pk.int}"
        if engineer.user_id:
            user = engineer.user
            user.is_active, user.display_name = False, name
            user.email, user.first_name, user.last_name = f"{user.pk.hex}@former.invalid", "", ""
            user.set_unusable_password()
            user.save()
            revoke_sessions(user)
            EmailAddress.objects.filter(user=user).delete()
            Authenticator.objects.filter(user=user).delete()
            PushSubscription.objects.filter(user=user).delete()
            ApiToken.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=now)
        engineer.full_name, engineer.email, engineer.alias = name, None, ""
        engineer.user, engineer.is_active = None, False
        engineer.version += 1
        engineer.save()
        history = apps.get_model("org", "EngineerEvent")
        history.objects.filter(pgh_obj_id=engineer.pk).delete()
        anonymised += 1
    subscription_cutoff = instant_offset(now, -90)
    PushSubscription.objects.filter(
        Q(last_success_at__lt=subscription_cutoff)
        | Q(last_success_at__isnull=True, created_at__lt=subscription_cutoff)
    ).delete()
    RequestLimit.objects.filter(created_at__lt=instant_offset(now, -2)).delete()
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM tsc_cache WHERE expires < %s", [now])
    backup = AppSetting.objects.filter(key="last_physical_backup").values_list("value", flat=True).first()
    stale = backup_overdue(datetime.fromisoformat(backup) if backup else None, now)
    if stale and settings.OPS_MAILBOX:
        previous = AppSetting.objects.filter(key="backup_alert_sent").values_list("value", flat=True).first()
        if previous != now.date().isoformat():
            send_mail(
                "Team ScoreCard physical backup is overdue",
                "The last successful physical backup is older than 26 hours or absent. Check the restricted operations runbook.",
                settings.DEFAULT_FROM_EMAIL,
                [settings.OPS_MAILBOX],
                fail_silently=False,
            )
            AppSetting.objects.update_or_create(
                key="backup_alert_sent", defaults={"value": now.date().isoformat()}
            )
    return {"anonymised_leavers": anonymised, "backup_overdue": stale}
