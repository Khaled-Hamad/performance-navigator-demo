import time
from datetime import date

import factory
import pytest
from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.contrib.auth.models import Group
from django.db import connection
from django.test import Client

from teamscorecard.accounts.models import User
from teamscorecard.org.models import Engineer, JobRole, SupportTeam, WorkCategory


@pytest.fixture(autouse=True)
def isolated_postgresql_queue(request):
    database_fixtures = {"db", "transactional_db", "live_server", "actors"}
    if not request.node.get_closest_marker("django_db") and not database_fixtures.intersection(
        request.fixturenames
    ):
        yield
        return
    request.getfixturevalue("_django_db_helper")
    assert connection.settings_dict["NAME"].startswith("test_")

    def clear():
        # Django's database flush excludes Procrastinate's unmanaged tables.
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM procrastinate_periodic_defers")
            cursor.execute("DELETE FROM procrastinate_jobs")
            cursor.execute("DELETE FROM procrastinate_workers")

    clear()
    try:
        yield
    finally:
        clear()


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    email = factory.Sequence(lambda n: f"fictional-{n}@example.com")
    display_name = factory.Sequence(lambda n: f"Fictional colleague {n}")


class TeamFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SupportTeam

    name = factory.Sequence(lambda n: f"Fictional team {n}")
    office = "Cairo"
    time_zone = "Africa/Cairo"


class EngineerFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Engineer

    user = factory.SubFactory(UserFactory)
    email = factory.LazyAttribute(lambda row: row.user.email)
    full_name = factory.LazyAttribute(lambda row: row.user.display_name)
    team = factory.SubFactory(TeamFactory)
    job_role = factory.LazyFunction(lambda: JobRole.objects.get_or_create(name="Support Engineer")[0])
    start_date = date(2025, 1, 1)
    career_level = "l1"


@pytest.fixture
def actors(db, settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.DEFAULT_FROM_EMAIL = "scorecard@example.com"
    settings.ASSISTANT_ENABLED = True
    team = TeamFactory()
    other = TeamFactory(name="Other team", office="Dublin", time_zone="Europe/Dublin", work_week="mon_fri")
    employee = EngineerFactory(team=team)
    peer = EngineerFactory(team=team)
    outsider = EngineerFactory(team=other)
    manager = EngineerFactory(team=team)
    leader = UserFactory()
    ops = UserFactory()
    plain = UserFactory()
    users = {
        "engineer": employee.user,
        "peer": peer.user,
        "other": outsider.user,
        "manager": manager.user,
        "leadership": leader,
        "ops": ops,
        "plain": plain,
    }
    for role, user in users.items():
        group = {"manager": "team_manager", "leadership": "leadership_viewer", "ops": "ops_admin"}.get(
            role, "engineer"
        )
        user.groups.add(Group.objects.get_or_create(name=group)[0])
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        Authenticator.objects.create(user=user, type="totp", data={"secret": "TEST-ONLY"})
        if role == "ops":
            Authenticator.objects.create(user=user, type="webauthn", data={"name": "Test factor"})
    team.manager = manager.user
    team.save()
    category = WorkCategory.objects.create(
        name="Case work", group="case_work", is_productive=True, requires_case=True
    )
    return {
        **users,
        "employee": employee,
        "peer_profile": peer,
        "outsider": outsider,
        "manager_profile": manager,
        "team": team,
        "other_team": other,
        "category": category,
    }


@pytest.fixture
def signed_client():
    def create(user, reauth=True):
        client = Client()
        client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")
        if reauth:
            session = client.session
            session["account_authentication_methods"] = [
                {"method": "password", "at": time.time(), "reauthenticated": True}
            ]
            session.save()
        return client

    return create
