from dataclasses import dataclass

from django.db import models
from django.forms import modelform_factory

from teamscorecard.career.models import Certification, PromotionEvidence
from teamscorecard.core.forms import secure_formfield
from teamscorecard.core.models import AppSetting
from teamscorecard.jobs.models import JobSetting
from teamscorecard.notify.models import ReminderLog
from teamscorecard.org.models import (
    CertTrack,
    Engineer,
    JobRole,
    KpiTarget,
    LadderRequirement,
    PublicHoliday,
    ShiftTemplate,
    Skill,
    SkillArea,
    SupportTeam,
    WorkCategory,
    Workload,
)
from teamscorecard.schedule.models import ScheduleDay
from teamscorecard.scorecards.models import CoachingNote, QualityScore, WeeklyScorecard
from teamscorecard.skills.models import SkillRating


@dataclass(frozen=True)
class Resource:
    model: type[models.Model]
    title: str
    fields: tuple[str, ...]
    columns: tuple[str, ...]
    reference: bool = False
    read_only: bool = False

    def form(self):
        return modelform_factory(self.model, fields=self.fields, formfield_callback=secure_formfield)


RESOURCES = {
    "teams": Resource(
        SupportTeam,
        "Support teams",
        (
            "name",
            "office",
            "time_zone",
            "work_week",
            "working_days",
            "standard_hours",
            "reminder_time",
            "escalation_days",
            "reminder_channel",
            "min_staffing",
            "manager",
            "technical_advisor",
            "is_active",
        ),
        ("name", "office", "time_zone", "work_week"),
        True,
    ),
    "categories": Resource(
        WorkCategory,
        "Work categories",
        (
            "name",
            "group",
            "is_productive",
            "is_available",
            "requires_case",
            "counts_as_training",
            "counts_as_mentorship",
            "counts_as_escalation",
            "colour",
            "sort_order",
            "is_active",
        ),
        ("name", "group", "is_productive"),
        True,
    ),
    "targets": Resource(
        KpiTarget,
        "KPI targets",
        (
            "name",
            "kpi",
            "scope",
            "team",
            "job_role",
            "engineer",
            "target",
            "amber",
            "red",
            "direction",
            "effective_from",
            "effective_to",
            "is_active",
        ),
        ("name", "kpi", "scope", "target", "amber", "red"),
        True,
    ),
    "holidays": Resource(
        PublicHoliday,
        "Public holidays",
        ("name", "date", "office", "half_day", "is_active"),
        ("name", "date", "office"),
        True,
    ),
    "skills": Resource(
        Skill,
        "Skills",
        ("name", "area", "description", "is_critical", "min_coverage", "is_active"),
        ("name", "area", "is_critical", "min_coverage"),
        True,
    ),
    "ladder": Resource(
        LadderRequirement,
        "Career ladder",
        (
            "name",
            "level",
            "evidence_type",
            "mandatory",
            "accepted_exam_codes",
            "description",
            "sort_order",
            "is_active",
        ),
        ("name", "level", "evidence_type", "mandatory"),
        True,
    ),
    "roles": Resource(
        JobRole, "Job roles", ("name", "is_lead", "sort_order", "is_active"), ("name", "is_lead"), True
    ),
    "shifts": Resource(
        ShiftTemplate,
        "Shift templates",
        ("name", "start", "end", "hours", "sort_order", "is_active"),
        ("name", "start", "end", "hours"),
        True,
    ),
    "workloads": Resource(Workload, "Workloads", ("name", "sort_order", "is_active"), ("name",), True),
    "areas": Resource(SkillArea, "Skill areas", ("name", "sort_order", "is_active"), ("name",), True),
    "tracks": Resource(
        CertTrack, "Certification tracks", ("name", "sort_order", "is_active"), ("name",), True
    ),
    "engineers": Resource(
        Engineer,
        "Engineers",
        (
            "full_name",
            "email",
            "alias",
            "user",
            "team",
            "job_role",
            "default_shift",
            "work_mode",
            "primary_queue",
            "start_date",
            "left_on",
            "capacity_hours",
            "career_level",
            "depth_area",
            "is_active",
        ),
        ("full_name", "team", "job_role", "work_mode"),
    ),
    "quality-scores": Resource(
        QualityScore,
        "Quality scores",
        ("engineer", "month", "csat_pct", "csat_responses", "quality_audit_pct", "audits", "source", "notes"),
        ("engineer", "month", "csat_pct", "quality_audit_pct"),
    ),
    "coaching": Resource(
        CoachingNote,
        "Coaching notes",
        (
            "engineer",
            "date",
            "title",
            "type",
            "summary",
            "agreed_actions",
            "follow_up_date",
            "shared_with_engineer",
        ),
        ("engineer", "date", "title", "shared_with_engineer"),
    ),
    "certifications": Resource(
        Certification,
        "Certifications",
        (
            "engineer",
            "exam_code",
            "title",
            "tier",
            "track",
            "status",
            "earned_on",
            "renewal_due",
            "partner_skilling",
            "exam_retiring",
            "credential_url",
        ),
        ("engineer", "exam_code", "title", "status", "renewal_due"),
    ),
    "evidence": Resource(
        PromotionEvidence,
        "Promotion evidence",
        (
            "engineer",
            "requirement",
            "target_level",
            "evidence_type",
            "status",
            "cycle",
            "description",
            "link",
        ),
        ("engineer", "cycle", "evidence_type", "status"),
    ),
    "scorecards": Resource(
        WeeklyScorecard,
        "Weekly scorecards",
        ("manager_comment",),
        (
            "engineer",
            "week_start",
            "utilization_pct",
            "compliance_pct",
            "cases_resolved",
            "overall_status",
            "fcr_pct",
            "aht_hours",
            "mentorship_hours",
            "csat_pct",
            "quality_audit_pct",
        ),
    ),
    "reminders": Resource(
        ReminderLog,
        "Reminder logs",
        ("engineer", "date", "reminder_type", "channel", "sent_at", "result", "detail"),
        ("engineer", "date", "reminder_type", "channel", "sent_at", "result"),
        read_only=True,
    ),
    "skill-ratings": Resource(
        SkillRating,
        "Skill ratings",
        (
            "engineer",
            "skill",
            "self_level",
            "validated_level",
            "target_level",
            "wants_to_grow",
            "assessed_on",
            "evidence",
            "development_action",
        ),
        ("engineer", "skill", "self_level", "validated_level", "target_level", "assessed_on"),
        read_only=True,
    ),
    "schedule-days": Resource(
        ScheduleDay,
        "Schedule days",
        ("engineer", "date", "shift", "start_at", "end_at", "planned_hours", "availability", "notes"),
        ("engineer", "date", "availability", "planned_hours", "source"),
    ),
    "settings": Resource(AppSetting, "Application settings", ("value",), ("key", "value"), True),
    "jobs": Resource(
        JobSetting, "Job settings", ("enabled", "params"), ("job_code", "enabled", "params"), True
    ),
}
