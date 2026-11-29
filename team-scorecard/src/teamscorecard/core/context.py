from django.conf import settings

from teamscorecard.accounts.policy import can, has_role, managed_teams
from teamscorecard.org.models import Engineer


def _review_counts(user, reviewer):
    if not reviewer:
        return {"review_log_count": 0, "review_leave_count": 0, "review_count": 0}
    from teamscorecard.daylog.models import DailyLog
    from teamscorecard.schedule.models import LeaveRequest

    teams = managed_teams(user)
    logs = DailyLog.objects.filter(engineer__team__in=teams, status="submitted").exclude(engineer__user=user)
    leaves = LeaveRequest.objects.filter(engineer__team__in=teams, status="requested").exclude(
        engineer__user=user
    )
    log_count, leave_count = logs.count(), leaves.count()
    return {
        "review_log_count": log_count,
        "review_leave_count": leave_count,
        "review_count": log_count + leave_count,
    }


def _navigation(path, *, profile, reviewer, analyst, ops, reference, assistant):
    groups: list[dict[str, object]] = []
    by_href: dict[str, dict[str, str | bool]] = {}

    def add(title, links):
        if links:
            items = [
                {"href": href, "label": label, "short": short, "icon": icon, "current": path == href}
                for href, label, short, icon in links
            ]
            groups.append({"title": title, "links": items})
            by_href.update({item["href"]: item for item in items})

    personal = [
        ("/my", "My day", "My day", "home"),
        ("/my/log", "Log my day", "Log day", "edit"),
        ("/my/scorecard", "My scorecard", "Scorecard", "chart"),
        ("/my/leave", "My schedule & leave", "Schedule", "calendar"),
    ]
    if profile:
        add("Workspace", personal[:2])
    if reviewer or analyst:
        add(
            "Team operations",
            [
                ("/console", "Team Today", "Team Today", "home"),
                *([("/review", "Review queue", "Review", "inbox")] if reviewer else []),
                ("/console/logs", "Daily logs", "Logs", "edit"),
                ("/console/calendar", "Team Calendar", "Calendar", "calendar"),
                ("/console/reminders", "Reminder logs", "Reminders", "inbox"),
                ("/console/engineers", "Engineers", "Engineers", "people"),
            ],
        )
    add(
        "Scheduling",
        [
            *([personal[3]] if profile else []),
            ("/team/schedule", "Team schedule", "Schedule", "calendar"),
            *(
                [
                    ("/console/schedule", "Schedule planner", "Planner", "calendar"),
                    ("/console/leave", "Leave requests", "Requests", "calendar"),
                ]
                if reviewer or analyst
                else []
            ),
        ],
    )
    add(
        "Performance",
        [
            *([personal[2]] if profile else []),
            *(
                [
                    ("/console/scorecards", "Weekly scorecards", "Scorecards", "chart"),
                    ("/console/quality-scores", "Quality scores", "Quality", "target"),
                ]
                if reviewer or analyst
                else []
            ),
            *([("/console/coaching", "Coaching notes", "Coaching", "chat")] if reviewer else []),
        ],
    )
    add(
        "Development",
        [
            *(
                [
                    ("/my/skills", "My skills", "Skills", "grid"),
                    ("/my/growth", "My growth", "Growth", "book"),
                ]
                if profile
                else []
            ),
            *(
                [
                    ("/skills/matrix", "Skill Matrix", "Matrix", "grid"),
                    ("/console/skill-ratings", "Skill ratings", "Ratings", "chart"),
                    ("/console/certifications", "Certifications", "Certificates", "book"),
                    ("/console/evidence", "Promotion evidence", "Evidence", "book"),
                ]
                if reviewer or analyst
                else []
            ),
            *([("/console/promotion", "Promotion readiness", "Readiness", "target")] if reviewer else []),
        ],
    )
    if analyst:
        add(
            "Insights",
            [
                (f"/analytics/{slug}", label, short, "chart")
                for slug, label, short in [
                    ("overview", "Team overview", "Insights"),
                    ("time", "Utilization & time", "Time"),
                    ("cases", "Cases & backlog", "Cases"),
                    ("schedule", "Schedule & availability", "Availability"),
                    ("skills", "Skill coverage", "Coverage"),
                    ("data-quality", "Data quality", "Data quality"),
                    ("engineer-360", "Engineer 360", "Engineer 360"),
                    ("certifications", "Certifications & renewals", "Renewals"),
                ]
            ],
        )
    if ops:
        add(
            "Administration",
            [
                (f"/console/admin/{slug}", label, label, "settings")
                for slug, label in [
                    ("users", "Users & roles"),
                    ("settings", "Settings"),
                    ("channels", "Channels"),
                    ("jobs", "Jobs"),
                    ("jobs/runs", "Job history"),
                    ("imports", "Imports & exports"),
                    ("tokens", "API tokens"),
                    ("audit", "Audit log"),
                    ("readiness", "Go-live readiness"),
                ]
            ],
        )
    if reference:
        add(
            "Reference",
            [
                ("/directory", "Engineer directory", "Directory", "people"),
                ("/console/config", "Configuration" if ops else "Reference data", "Reference", "grid"),
            ],
        )
    add(
        "Account",
        [
            ("/notifications", "Notifications", "Updates", "inbox"),
            *([("/assistant", "Assistant", "Assistant", "chat")] if assistant else []),
            ("/my/settings", "My settings", "More", "settings"),
            ("/accounts/2fa/", "Security & MFA", "Security", "lock"),
        ],
    )
    primary: tuple[str, ...]
    if reviewer and profile:
        primary = ("/console", "/review", "/my", "/my/log")
    elif profile:
        primary = ("/my", "/my/log", "/my/scorecard", "/my/leave")
    elif reviewer:
        primary = ("/console", "/review", "/team/schedule", "/analytics/overview")
    elif analyst:
        primary = ("/console", "/analytics/overview", "/team/schedule", "/directory")
    else:
        primary = ("/team/schedule", "/directory", "/notifications")
    return groups, [by_href[href] for href in (*primary, "/my/settings") if href in by_href]


def shell(request):
    user = request.user
    workspace = user.is_authenticated and user.is_active and not request.path.startswith("/accounts/")
    reviewer = workspace and can(user, "reviewer")
    ops = workspace and has_role(user, "ops_admin")
    analyst = workspace and (reviewer or has_role(user, "leadership_viewer"))
    profile = workspace and Engineer.objects.filter(user=user).exists()
    reference = workspace and can(user, "reference")
    assistant = profile and settings.ASSISTANT_ENABLED
    groups, primary = (
        _navigation(
            request.path,
            profile=profile,
            reviewer=reviewer,
            analyst=analyst,
            ops=ops,
            reference=reference,
            assistant=assistant,
        )
        if workspace
        else ([], [])
    )
    return {
        "app_env": settings.APP_ENV,
        "is_reviewer": reviewer,
        "is_ops": ops,
        "is_analyst": analyst,
        "has_engineer_profile": profile,
        "assistant_enabled": assistant,
        "nav_groups": groups,
        "mobile_links": primary,
        **(_review_counts(user, reviewer) if request.path == "/my" else {}),
    }
