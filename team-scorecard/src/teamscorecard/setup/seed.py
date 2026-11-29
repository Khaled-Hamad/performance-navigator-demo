import random
from datetime import date, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import transaction

from teamscorecard.accounts.policy import ROLES
from teamscorecard.career.models import Certification, PromotionEvidence
from teamscorecard.core.defaults import DEFAULTS
from teamscorecard.core.models import AppSetting
from teamscorecard.daylog.models import DailyLog, TimeEntry
from teamscorecard.jobs.models import JobSetting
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
from teamscorecard.rules.calendar import (
    dates,
    is_full_holiday,
    is_team_working_day,
    is_working_day,
    month_shift,
)
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.workforce import current_cycle
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from teamscorecard.scorecards.models import QualityScore
from teamscorecard.skills.models import SkillRating

WORKLOADS = [
    "Exchange Online",
    "Exchange Server (on-premises)",
    "Hybrid & Migration",
    "Mail Flow & Protection",
    "Outlook & Clients",
    "Compliance & Security",
]
JOB_ROLES = [
    "Associate Support Engineer",
    "Support Engineer",
    "Senior Support Engineer",
    "Escalation Engineer",
    "Principal Engineer",
    "Technical Advisor",
    "Team Lead",
    "Manager",
]
CATEGORIES = [
    (
        "Case work (troubleshooting & customer contact)",
        "case_work",
        True,
        True,
        False,
        False,
        False,
        "#0F6CBD",
    ),
    ("Case collaboration / swarming", "case_work", True, False, False, False, False, "#2886DE"),
    ("Escalation & incident handling", "case_work", True, True, False, False, True, "#8764B8"),
    ("Knowledge & content (KB, wiki)", "non_case", True, False, False, False, False, "#038387"),
    ("Projects & initiatives", "non_case", True, False, False, False, False, "#498205"),
    ("Mentoring & coaching", "enablement", False, False, False, True, False, "#C239B3"),
    ("Training & readiness", "enablement", False, False, True, False, False, "#CA5010"),
    ("Meetings", "shrinkage", False, False, False, False, False, "#8A8886"),
    ("Admin & tooling", "shrinkage", False, False, False, False, False, "#605E5C"),
    ("Leave / OOF / holiday", "leave", False, False, False, False, False, "#A4262C"),
]
SKILLS = [
    ("Mail flow & connectors", 3, True, 3),
    ("Exchange Online Protection & Defender for Office 365", 3, True, 3),
    ("Hybrid configuration (HCW, free/busy, OAuth)", 2, True, 3),
    ("Mailbox migration (MRS, cutover, cross-tenant)", 2, False, 2),
    ("Exchange Server 2016/2019 administration", 1, True, 2),
    ("Autodiscover & Outlook connectivity", 4, True, 3),
    ("Outlook clients (classic, new Outlook, OWA)", 4, False, 2),
    ("Mobile & ActiveSync", 4, False, 2),
    ("Calendaring & resource mailboxes", 0, False, 2),
    ("Shared, group & public folder mailboxes", 0, False, 2),
    ("Authentication & permissions (modern auth, RBAC)", 0, True, 3),
    ("Retention, holds & eDiscovery", 5, False, 2),
    ("PowerShell & Graph automation", 6, False, 2),
    ("Log & trace analysis (message trace, HAR, Fiddler)", 6, False, 2),
    ("Customer communication & expectation setting", 7, True, 4),
    ("Escalation & incident management", 7, False, 2),
]
TEAM_TARGETS: list[tuple[str, int | float, int | float, int | float, bool]] = [
    ("utilization", 75, 70, 60, False),
    ("cases_resolved", 8, 6, 4, False),
    ("open_backlog", 12, 15, 20, True),
    ("compliance", 100, 95, 85, False),
    ("training_hours", 8, 6, 4, False),
    ("escalation_rate", 10, 12, 15, True),
    ("csat", 85, 80, 75, False),
    ("quality_audit", 90, 85, 80, False),
]
ROLE_TARGETS: list[tuple[int, str, int | float, int | float, int | float, bool]] = [
    (0, "cases_resolved", 10, 8, 6, False),
    (0, "aht", 2.5, 3, 4, True),
    (1, "fcr", 70, 60, 50, False),
    (1, "csat", 88, 85, 80, False),
    (2, "mentorship_hours", 6, 4, 2, False),
    (3, "mentorship_hours", 6, 4, 2, False),
    (4, "mentorship_hours", 8, 6, 4, False),
]
ASSOCIATE_CODES = ["AZ-104", "AB-650", "SC-300", "MD-102", "MS-700", "SC-200", "MS-102"]
JOB_TIMES = {
    "F1": "07:00",
    "F2": "team",
    "F3": "10:00",
    "F4": "13:00",
    "F5": "06:00",
    "F6": "08:00",
    "F7": "event",
    "F8": "manual",
    "F9": "09:00",
    "F10": "09:00",
}


@transaction.atomic
def reference_data():
    for role in ROLES:
        Group.objects.get_or_create(name=role)
    for key, value in DEFAULTS.items():
        AppSetting.objects.get_or_create(key=key, defaults={"value": value})
    for code, at in JOB_TIMES.items():
        JobSetting.objects.get_or_create(job_code=code, defaults={"params": {"time": at}})
    roles = [
        JobRole.objects.get_or_create(name=n, defaults={"sort_order": i, "is_lead": i >= 5})[0]
        for i, n in enumerate(JOB_ROLES)
    ]
    for name in WORKLOADS:
        Workload.objects.get_or_create(name=name)
    areas = [
        SkillArea.objects.get_or_create(name=name)[0]
        for name in WORKLOADS + ["Tools & Automation", "Professional skills"]
    ]
    for name in [
        "Azure",
        "Microsoft 365",
        "Security",
        "Power Platform",
        "Dynamics 365",
        "Networking",
        "Other",
    ]:
        CertTrack.objects.get_or_create(name=name)
    for i, (name, start, end, hours) in enumerate(
        [
            ("Morning", "07:00", "15:00", 8),
            ("Day", "09:00", "17:00", 8),
            ("Evening", "14:00", "22:00", 8),
            ("Night", "22:00", "06:00", 8),
            ("Flexible", None, None, 8),
            ("Weekend on-call", None, None, 8),
            ("Off", None, None, 0),
        ]
    ):
        ShiftTemplate.objects.get_or_create(
            name=name, defaults={"start": start, "end": end, "hours": hours, "sort_order": i}
        )
    teams = []
    for name, office, zone, week, reminder, channel in [
        ("Exchange Online - Cairo A", "Cairo", "Africa/Cairo", "sun_thu", "15:30", "push_email"),
        ("Exchange Hybrid - EMEA", "Dublin", "Europe/Dublin", "mon_fri", "16:00", "push"),
    ]:
        teams.append(
            SupportTeam.objects.get_or_create(
                name=name,
                defaults={
                    "office": office,
                    "time_zone": zone,
                    "work_week": week,
                    "reminder_time": time.fromisoformat(reminder),
                    "reminder_channel": channel,
                },
            )[0]
        )
    for i, (name, group, productive, case, training, mentoring, escalation, colour) in enumerate(CATEGORIES):
        WorkCategory.objects.get_or_create(
            name=name,
            defaults={
                "group": group,
                "is_productive": productive,
                "requires_case": case,
                "counts_as_training": training,
                "counts_as_mentorship": mentoring,
                "counts_as_escalation": escalation,
                "is_available": group != "leave",
                "sort_order": i + 1,
                "colour": colour,
            },
        )
    for name, area, critical, minimum in SKILLS:
        Skill.objects.get_or_create(
            name=name, defaults={"area": areas[area], "is_critical": critical, "min_coverage": minimum}
        )
    PublicHoliday.objects.get_or_create(name="Armed Forces Day", date=date(2026, 10, 6), office="Cairo")
    for team in teams:
        for kpi, target, amber, red, lower in TEAM_TARGETS:
            KpiTarget.objects.get_or_create(
                kpi=kpi,
                scope="team",
                team=team,
                effective_from=date(2026, 7, 1),
                defaults={
                    "name": f"{team.name}: {kpi}",
                    "target": target,
                    "amber": amber,
                    "red": red,
                    "direction": "lower_is_better" if lower else "higher_is_better",
                },
            )
    for index, kpi, target, amber, red, lower in ROLE_TARGETS:
        KpiTarget.objects.get_or_create(
            kpi=kpi,
            scope="role",
            job_role=roles[index],
            defaults={
                "name": f"{roles[index].name}: {kpi}",
                "target": target,
                "amber": amber,
                "red": red,
                "direction": "lower_is_better" if lower else "higher_is_better",
            },
        )
    for level in ("l1", "l2", "l3"):
        requirements = (
            [
                ("Azure Fundamentals certification", "certification", True, ["AZ-900"]),
                ("Microsoft 365 Fundamentals certification", "certification", True, ["AB-900", "MS-900"]),
            ]
            if level == "l1"
            else [
                ("Associate certification", "certification", True, ASSOCIATE_CODES),
                *(
                    [("Expert certification", "certification", True, ["AZ-305", "SC-100", "CCIE"])]
                    if level == "l3"
                    else []
                ),
                (f"Two quarters meeting the {'L1' if level == 'l2' else 'L2'} KPIs", "kpi_record", True, []),
                ("Case study presented to the panel", "case_study", True, []),
                ("Proof of mentoring", "mentoring", True, []),
                *(
                    [("Knowledge articles and training", "knowledge_article", False, [])]
                    if level == "l3"
                    else []
                ),
                ("Technical Defence Panel", "panel_defence", False, []),
            ]
        )
        for i, (name, kind, mandatory, codes) in enumerate(requirements):
            LadderRequirement.objects.get_or_create(
                level=level,
                name=name,
                defaults={
                    "evidence_type": kind,
                    "mandatory": mandatory,
                    "accepted_exam_codes": codes,
                    "sort_order": i,
                },
            )
    return teams


@transaction.atomic
def sample_data(today):
    if settings.APP_ENV == "production":
        raise ValidationError("Sample data is forbidden in production.")
    teams = reference_data()
    people = [
        ("Mariam Adel", 0, 2, 78),
        ("Omar Farouk", 0, 1, 26),
        ("Youssef Samir", 0, 0, 19),
        ("Nour Hassan", 0, 3, 107),
        ("Karim Mostafa", 0, 1, 10),
        ("Sara Novak", 1, 2, 89),
        ("Liam Byrne", 1, 1, 37),
        ("Ana Ribeiro", 1, 1, 30),
        ("Jonas Weber", 1, 3, 121),
        ("Priya Nair", 1, 1, 16),
    ]
    engineers = []
    for name, team_index, role_index, months in people:
        e, _ = Engineer.objects.get_or_create(
            email=name.lower().replace(" ", ".") + "@example.com",
            defaults={
                "full_name": name,
                "alias": name.split()[0].lower(),
                "team": teams[team_index],
                "job_role": JobRole.objects.get(name=JOB_ROLES[role_index]),
                "default_shift": ShiftTemplate.objects.get(name="Day"),
                "start_date": today - timedelta(days=months * 30),
                "career_level": "l1" if role_index == 0 else "l2" if role_index == 1 else "l3",
                "primary_queue": Workload.objects.get(name=WORKLOADS[team_index]),
                "is_sample": True,
            },
        )
        engineers.append(e)
    for index, engineer in enumerate(engineers):
        fact = Repository.team_fact(engineer.team)
        for day in dates(today - timedelta(days=56), today + timedelta(days=21)):
            working_day = is_team_working_day(fact, day)
            holiday = is_full_holiday(fact, day)
            ScheduleDay.objects.get_or_create(
                engineer=engineer,
                date=day,
                defaults={
                    "availability": "public_holiday"
                    if holiday
                    else "remote"
                    if working_day and index == 6
                    else "office"
                    if working_day
                    else "off",
                    "planned_hours": 8 if working_day else 0,
                    "source": "holiday_calendar" if holiday else "manual",
                    "shift": engineer.default_shift,
                },
            )
        for state, offset in [("approved", 7), ("requested", 14), ("rejected", 21)]:
            day = today + timedelta(days=offset)
            while not is_team_working_day(fact, day):
                day += timedelta(days=1)
            request, new_request = LeaveRequest.objects.get_or_create(
                engineer=engineer,
                start_date=day,
                end_date=day,
                defaults={
                    "leave_type": "annual",
                    "status": state,
                    "working_days": 1,
                    "approval_state": "pending" if state == "requested" else "decided",
                },
            )
            if state == "approved" and new_request:
                ScheduleDay.objects.filter(engineer=engineer, date=day).delete()
                ScheduleDay.objects.create(
                    engineer=engineer,
                    date=day,
                    availability="annual_leave",
                    source="leave_approval",
                    leave_request=request,
                    planned_hours=0,
                )
        Certification.objects.get_or_create(
            engineer=engineer,
            exam_code="AZ-104",
            defaults={
                "title": "Associate certification",
                "tier": "associate",
                "track": CertTrack.objects.get(name="Azure"),
                "status": "expired" if index == 4 else "earned",
                "earned_on": today - timedelta(days=330),
                "renewal_due": today - timedelta(days=1) if index == 4 else today + timedelta(days=35),
                "exam_retiring": index == 0,
                "partner_skilling": True,
            },
        )
        requirement = LadderRequirement.objects.filter(
            level="l3" if engineer.career_level == "l2" else "l2", evidence_type="case_study"
        ).first()
        if requirement is None:
            raise ValidationError("Reference data is missing the sample case-study requirement.")
        PromotionEvidence.objects.get_or_create(
            engineer=engineer,
            requirement=requirement,
            cycle=current_cycle(today),
            defaults={
                "target_level": requirement.level,
                "evidence_type": "case_study",
                "description": "Presented a fictional hybrid free/busy investigation with case numbers only.",
                "status": ["submitted", "accepted", "not_accepted"][index % 3],
            },
        )
    categories = WorkCategory.objects.filter(is_active=True).in_bulk(field_name="name")
    repo = Repository(engineers, today - timedelta(days=56), today)
    for e in engineers:
        fact = repo.engineers[str(e.pk)]
        working = [d for d in dates(today - timedelta(days=56), today) if is_working_day(fact, d)]
        missing = set(
            working[-3:-1]
            if e.full_name == "Karim Mostafa"
            else working[-2:-1]
            if e.full_name in {"Mariam Adel", "Omar Farouk"}
            else []
        )
        for day in working:
            if day in missing:
                continue
            randomizer = random.Random(f"{e.full_name}:{day.isoformat()}")
            state = (
                "draft"
                if day == today
                else "returned"
                if e.full_name == "Mariam Adel" and day == working[-4]
                else "approved"
            )
            log, created = DailyLog.objects.get_or_create(
                engineer=e,
                log_date=day,
                defaults={
                    "status": state,
                    "planned_hours": 8,
                    "new_cases": 3,
                    "cases_worked": 4,
                    "cases_resolved": 2,
                    "fcr_cases": 1,
                    "backlog": randomizer.randint(8, 23),
                    "highlights": "Resolved a long-running free/busy issue in a hybrid setup.",
                    "review_comment": "Please check the case split." if state == "returned" else "",
                },
            )
            if not created:
                continue
            hours = [
                Decimal(randomizer.randint(14, 24)) / 4,
                Decimal("0.5"),
                Decimal("0.25"),
                Decimal("0.25"),
                Decimal("0.25"),
                Decimal("0.5"),
                Decimal("0.5"),
                Decimal("0.5"),
                Decimal("0.5"),
                Decimal(0),
            ]
            productive = total = Decimal(0)
            for definition, value in zip(CATEGORIES, hours, strict=True):
                category = categories.get(definition[0])
                if category is None or not value:
                    continue
                TimeEntry.objects.create(
                    daily_log=log,
                    engineer=e,
                    entry_date=day,
                    category=category,
                    hours=value,
                    case_number="2610290040005678" if category.requires_case else "",
                )
                total += value
                productive += value if category.is_productive else 0
            log.total_hours, log.productive_hours = total, productive
            log.utilization_pct = productive / 8 * 100
            log.save()
        for offset in range(3):
            QualityScore.objects.get_or_create(
                engineer=e,
                month=month_shift(today, -offset),
                defaults={
                    "csat_pct": 87,
                    "quality_audit_pct": 91,
                    "csat_responses": 20,
                    "audits": 4,
                    "source": "Survey import",
                },
            )
        for skill in Skill.objects.all():
            seed = random.Random(f"{e.full_name}:{skill.name}")
            validated = seed.randint(0, 4)
            if skill.name == SKILLS[4][0]:
                validated = 3 if e.full_name == "Jonas Weber" else min(validated, 2)
            if skill.name == SKILLS[10][0]:
                validated = 3 if e.full_name == "Nour Hassan" else min(validated, 2)
            SkillRating.objects.get_or_create(
                engineer=e,
                skill=skill,
                defaults={
                    "self_level": min(4, validated + 1),
                    "validated_level": validated,
                    "target_level": 3,
                    "wants_to_grow": validated < 3,
                    "assessed_on": today,
                    "validated_on": today - timedelta(days=7),
                    "development_action": "Shadow the SME on two cases this month.",
                },
            )
    return engineers


@transaction.atomic
def pilot_data(email, today):
    from teamscorecard.accounts.models import User

    teams = reference_data()
    user = User.objects.filter(email__iexact=email).first()
    engineer, _ = Engineer.objects.get_or_create(
        email=email.lower(),
        defaults={
            "full_name": user.display_name if user else "Pilot administrator",
            "user": user,
            "team": teams[0],
            "job_role": JobRole.objects.get(name="Technical Advisor"),
            "start_date": today - timedelta(days=365),
        },
    )
    fact = Repository.team_fact(engineer.team)
    working = [day for day in dates(today - timedelta(days=30), today) if is_team_working_day(fact, day)][
        -11:
    ]
    category = WorkCategory.objects.get(sort_order=1)
    for day in working:
        log, created = DailyLog.objects.get_or_create(
            engineer=engineer,
            log_date=day,
            defaults={
                "status": "draft" if day == today else "submitted",
                "planned_hours": 8,
                "total_hours": 8,
                "productive_hours": 8,
                "utilization_pct": 100,
                "cases_resolved": 2,
                "fcr_cases": 1,
            },
        )
        if created:
            TimeEntry.objects.create(
                daily_log=log,
                engineer=engineer,
                entry_date=day,
                category=category,
                hours=8,
                case_number="2610290040005678",
            )
    if user:
        user.groups.add(Group.objects.get(name="engineer"), Group.objects.get(name="team_manager"))
        for team in teams:
            team.manager = team.technical_advisor = user
            team.save()
    return engineer
