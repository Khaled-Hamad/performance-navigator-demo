from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import Group

from teamscorecard.accounts.models import User
from teamscorecard.daylog.models import DailyLog, TimeEntry
from teamscorecard.org.models import Engineer, JobRole, KpiTarget, SupportTeam, WorkCategory
from teamscorecard.rules.repository import Repository
from teamscorecard.scorecards.models import QualityScore
from teamscorecard.setup.seed import sample_data

TODAY = date(2026, 10, 29)


def build():
    people = sample_data(TODAY)
    custom, _ = SupportTeam.objects.get_or_create(
        name="Golden Tuesday-Saturday",
        defaults={
            "office": "Custom office",
            "time_zone": "Europe/Dublin",
            "work_week": "custom",
            "working_days": [2, 3, 4, 5, 6],
            "reminder_channel": "email",
        },
    )
    person, _ = Engineer.objects.get_or_create(
        email="golden.custom@example.com",
        defaults={
            "full_name": "Golden Custom",
            "team": custom,
            "job_role": JobRole.objects.get(name="Support Engineer"),
            "career_level": "l1",
            "start_date": date(2026, 9, 1),
        },
    )
    category = WorkCategory.objects.get(sort_order=1)
    from teamscorecard.rules.calendar import dates, is_team_working_day

    for day in dates(TODAY - timedelta(days=56), TODAY):
        if not is_team_working_day(Repository.team_fact(custom), day):
            continue
        log, created = DailyLog.objects.get_or_create(
            engineer=person,
            log_date=day,
            defaults={
                "status": "draft" if day == TODAY else "approved",
                "cases_resolved": 3,
                "fcr_cases": 3,
                "new_cases": 4,
                "backlog": 6,
                "planned_hours": 8,
                "total_hours": 8,
                "productive_hours": 8,
                "utilization_pct": 100,
            },
        )
        if created:
            TimeEntry.objects.create(
                daily_log=log,
                engineer=person,
                entry_date=day,
                category=category,
                hours=8,
                case_number="2610290040005678",
            )
    KpiTarget.objects.get_or_create(
        name="Golden personal override",
        defaults={
            "engineer": person,
            "scope": "engineer",
            "kpi": "cases_resolved",
            "target": Decimal(20),
            "amber": Decimal(18),
            "red": Decimal(15),
            "direction": "higher_is_better",
        },
    )
    KpiTarget.objects.get_or_create(
        name="Golden team lower priority",
        defaults={
            "team": custom,
            "scope": "team",
            "kpi": "cases_resolved",
            "target": Decimal(8),
            "amber": Decimal(6),
            "red": Decimal(4),
            "direction": "higher_is_better",
        },
    )
    KpiTarget.objects.get_or_create(
        name="Golden level overall",
        defaults={
            "engineer": person,
            "scope": "engineer",
            "kpi": "mentorship_hours",
            "target": Decimal(8),
            "amber": Decimal(6),
            "red": Decimal(4),
            "direction": "higher_is_better",
        },
    )
    QualityScore.objects.get_or_create(
        engineer=person,
        month=date(2026, 10, 1),
        defaults={"csat_pct": Decimal(95), "quality_audit_pct": Decimal(97)},
    )
    people.append(person)
    for engineer in people:
        user, _ = User.objects.get_or_create(
            email=engineer.email, defaults={"display_name": engineer.full_name}
        )
        user.groups.add(Group.objects.get(name="engineer"))
        engineer.user = user
        engineer.save()
    return people


def cases(people):
    from teamscorecard.rules.calendar import week_start

    for engineer in people:
        current = week_start(Repository.team_fact(engineer.team), TODAY)
        for offset in range(7, -1, -1):
            start = current - timedelta(days=7 * offset)
            end = min(start + timedelta(days=6), TODAY)
            yield engineer, start, end
