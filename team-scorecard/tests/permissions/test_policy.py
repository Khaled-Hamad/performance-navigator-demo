import pytest
from django.contrib.auth.models import Group

from teamscorecard.accounts.models import User
from teamscorecard.accounts.policy import can, managed_teams
from teamscorecard.org.models import Engineer, JobRole, SupportTeam

pytestmark = pytest.mark.django_db


def test_manager_role_required_and_anti_self_review():
    user = User.objects.create_user("manager@example.com")
    team = SupportTeam.objects.create(name="Test", office="Cairo", time_zone="Africa/Cairo", manager=user)
    role = JobRole.objects.create(name="Lead", is_lead=True)
    engineer = Engineer.objects.create(
        full_name="Fictional engineer", email=user.email, user=user, team=team, job_role=role
    )
    assert not managed_teams(user).exists()
    user.groups.add(Group.objects.get_or_create(name="team_manager")[0])
    assert managed_teams(user).filter(pk=team.pk).exists()
    assert not can(user, "approve", engineer)
    user.groups.add(Group.objects.get_or_create(name="ops_admin")[0])
    assert not can(user, "approve", engineer)
    assert not can(user, "anything_unrecognised", engineer)
