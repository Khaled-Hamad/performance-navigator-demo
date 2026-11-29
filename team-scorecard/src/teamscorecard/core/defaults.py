DEFAULTS = {
    "BACKFILL_DAYS": 7,
    "WARN_DAY_HOURS": 12,
    "MAX_DAY_HOURS": 16,
    "QUALITY_LOOKBACK_MONTHS": 3,
    "APPROVAL_EXPIRY_DAYS": 14,
    "LEAVE_AHEAD_DAYS": 365,
    "REVIEW_WINDOW_DAYS": 90,
    "CASE_NUMBER_PATTERN": r"^[A-Za-z0-9-]{6,30}$",
    "COVERAGE_LEVEL": 3,
    "ALERT_LOW_UTIL_WEEKS": 2,
    "ALERT_HIGH_UTIL_WEEKS": 3,
    "ALERT_HIGH_UTIL_PCT": 90,
    "ALERT_COMPLIANCE_PCT": 85,
    "RENEWAL_WINDOW_DAYS": 90,
    "RETENTION_REMINDERS_DAYS": 400,
    "RETENTION_NOTIFICATIONS_DAYS": 90,
    "RETENTION_JOB_RUNS_DAYS": 180,
    "RETENTION_SECURITY_DAYS": 400,
    "RETENTION_ASSISTANT_DAYS": 90,
    "RETENTION_PERFORMANCE_DAYS": 1095,
    "PANEL_RULES": "Evidence must be reviewed independently. Readiness is a conversation aid, not a promotion decision.",
    "LEVEL_DESCRIPTIONS": {
        "l1": "Build independent support practice.",
        "l2": "Demonstrate technical ownership and mentoring.",
        "l3": "Lead deep technical practice and develop others.",
    },
}


def setting(key):
    from .models import AppSetting

    row = AppSetting.objects.filter(key=key).values_list("value", flat=True).first()
    return DEFAULTS[key] if row is None else row
