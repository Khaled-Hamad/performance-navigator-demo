from django.core.exceptions import PermissionDenied
from django.db.models import Q

ROLES = ("engineer", "team_manager", "ops_admin", "leadership_viewer")


def has_role(user, role):
    if not user.is_authenticated or not user.is_active:
        return False
    names = getattr(user, "_request_role_names", None)
    return role in names if names is not None else user.groups.filter(name=role).exists()


def managed_teams(user):
    from teamscorecard.org.models import SupportTeam

    teams = SupportTeam.objects.filter(is_active=True)
    if has_role(user, "ops_admin"):
        return teams
    if not has_role(user, "team_manager"):
        return teams.none()
    return teams.filter(
        Q(manager=user) | Q(technical_advisor=user) | Q(engineer__user=user, engineer__job_role__is_lead=True)
    ).distinct()


def visible_personal(queryset, user):
    if not user.is_authenticated or not user.is_active:
        return queryset.none()
    model = queryset.model.__name__
    own = "user" if model == "Engineer" else "engineer__user"
    team = "team" if model == "Engineer" else "engineer__team"
    ops = has_role(user, "ops_admin")
    leader = has_role(user, "leadership_viewer")
    if model == "CoachingNote":
        if ops:
            return queryset
        return queryset.filter(
            Q(engineer__team__in=managed_teams(user)) | Q(engineer__user=user, shared_with_engineer=True)
        )
    if ops or leader:
        return queryset
    return queryset.filter(Q(**{own: user}) | Q(**{f"{team}__in": managed_teams(user)}))


def can(user, action, obj=None):
    if not user.is_authenticated or not user.is_active:
        return False
    ops = has_role(user, "ops_admin")
    if action in {"reference", "directory"}:
        return any(has_role(user, role) for role in ROLES)
    if action == "admin":
        return ops
    if action == "analytics":
        return (
            ops
            or has_role(user, "leadership_viewer")
            or bool(getattr(user, "_request_team_ids", None))
            or managed_teams(user).exists()
        )
    if action == "reviewer":
        teams = getattr(user, "_request_team_ids", None)
        return ops or (bool(teams) if teams is not None else managed_teams(user).exists())
    if obj is None:
        return False
    engineer = obj if obj.__class__.__name__ == "Engineer" else getattr(obj, "engineer", None)
    if engineer is None:
        return ops if action == "write" else action == "read"
    own = engineer.user_id == user.pk
    teams = getattr(user, "_request_team_ids", None)
    reviewer = ops or (
        engineer.team_id in teams
        if teams is not None
        else managed_teams(user).filter(pk=engineer.team_id).exists()
    )
    if action in {"approve", "return", "reopen", "decide", "validate", "accept"}:
        return reviewer and not own
    if action == "read_reason":
        return own or reviewer
    if action == "read":
        if obj.__class__.__name__ == "CoachingNote":
            return reviewer or (own and obj.shared_with_engineer)
        return own or reviewer or has_role(user, "leadership_viewer")
    if action == "write":
        return own or reviewer
    return False


def require(user, action, obj=None):
    if not can(user, action, obj):
        raise PermissionDenied("This action is not permitted. You cannot review your own records.")
