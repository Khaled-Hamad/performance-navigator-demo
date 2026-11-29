from teamscorecard.core.defaults import setting
from teamscorecard.org.models import Skill
from teamscorecard.rules.calendar import dates, upcoming_days
from teamscorecard.rules.display import label, metric, short_week_label
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.workforce import coverage, staffing
from teamscorecard.schedule.models import LeaveRequest


def day_label(day):
    return f"{day:%a} {day.day} {day:%b}"


def manager_digest(team, today, previous, snapshots, repo):
    score_rows = []
    for row in snapshots:
        score_rows.append(
            [
                row.engineer.full_name,
                metric(row.utilization_pct, "utilization"),
                metric(row.compliance_pct, "compliance"),
                metric(row.cases_resolved, "cases_resolved"),
                metric(row.backlog_end, "open_backlog"),
                metric(row.fcr_pct, "fcr"),
                metric(row.csat_pct, "csat"),
                label(row.overall_status) if row.overall_status else "No status",
                short_week_label(row.days_scheduled),
            ]
        )
    end = upcoming_days(today)[-1]
    leave = LeaveRequest.objects.filter(
        engineer__team=team, status="approved", start_date__lte=end, end_date__gte=today
    ).select_related("engineer")
    dips = []
    fact = Repository.team_fact(team, repo.holidays)
    for day in dates(today, end):
        state = staffing(fact, day, tuple(repo.engineers.values()), repo.schedules)
        if state["below_minimum"]:
            dips.append(
                [
                    day_label(day),
                    str(state["available"]),
                    str(state["minimum"]),
                    "Estimate" if state["estimate"] else "Scheduled",
                ]
            )
    ratings = list(Repository.ratings([e for e in repo.people if e.is_active and e.left_on is None]))
    gaps = []
    for skill in Skill.objects.filter(is_active=True, area__is_active=True).select_related("area"):
        state = coverage(
            Repository.skill_facts([r for r in ratings if r.skill_id == skill.pk]),
            setting("COVERAGE_LEVEL"),
            skill.min_coverage,
        )
        if state["below_minimum"] or state["single_point_of_failure"]:
            gaps.append(
                [
                    skill.name,
                    str(state["proficient"]),
                    str(state["minimum"]),
                    "Yes" if state["single_point_of_failure"] else "No",
                    ", ".join(candidate.name for candidate in state["next_in_line"]) or "None yet",
                ]
            )
    return {
        "team": team.name,
        "links": [
            {"label": "Team Today", "path": "/console"},
            {"label": "Analytics", "path": f"/analytics/overview?team={team.pk}&date={previous}"},
        ],
        "sections": [
            {
                "title": f"Scorecards - week of {day_label(previous)}",
                "headers": [
                    "Engineer",
                    "Utilization",
                    "Compliance",
                    "Cases resolved",
                    "Backlog",
                    "First-contact resolution",
                    "CSAT",
                    "Overall",
                    "Week note",
                ],
                "rows": score_rows,
                "empty": "No scorecards for last week yet",
            },
            {
                "title": "Approved leave - next 14 days",
                "headers": ["Engineer", "From", "To", "Type"],
                "rows": [
                    [
                        row.engineer.full_name,
                        day_label(row.start_date),
                        day_label(row.end_date),
                        row.get_leave_type_display(),
                    ]
                    for row in leave
                ],
                "empty": "No approved leave.",
            },
            {
                "title": "Staffing dips - next 14 days",
                "headers": ["Date", "Available", "Minimum", "Basis"],
                "rows": dips,
                "empty": "No staffing dips.",
            },
            {
                "title": "Skill coverage gaps and single points of failure",
                "headers": ["Skill", "Proficient", "Minimum", "Single point of failure", "Next in line"],
                "rows": gaps,
                "empty": "No skill coverage gaps or single points of failure.",
            },
        ],
    }
