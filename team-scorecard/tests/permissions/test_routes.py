import pytest
from django.test import Client

from teamscorecard.console.resources import RESOURCES

pytestmark = pytest.mark.django_db

PERSONAL = [
    "/",
    "/my",
    "/my/log",
    "/my/scorecard",
    "/my/leave",
    "/my/skills",
    "/my/growth",
    "/my/growth/certification",
    "/my/growth/evidence",
    "/my/settings",
    "/notifications",
    "/assistant",
    "/team/schedule",
]
CONSOLE = [
    "/console",
    "/review",
    "/console/logs",
    "/console/calendar",
    "/console/schedule",
    "/console/skills",
    "/console/promotion",
    "/console/config",
]
ADMIN = [
    "/console/admin/users",
    "/console/admin/readiness",
    "/console/admin/audit",
    "/console/admin/channels",
    "/console/admin/jobs/runs",
]
ANALYTICS = [
    "/analytics/" + page
    for page in [
        "overview",
        "time",
        "cases",
        "schedule",
        "skills",
        "data-quality",
        "engineer-360",
        "certifications",
    ]
]


@pytest.mark.parametrize("role", ["engineer", "manager", "ops", "leadership", "plain"])
def test_pages_never_raise(actors, signed_client, role):
    client = signed_client(actors[role])
    for path in PERSONAL + CONSOLE + ADMIN + ANALYTICS:
        response = client.get(path, secure=True)
        assert response.status_code in {200, 302, 403, 404}, (role, path, response.status_code)
        csp = response.headers["Content-Security-Policy"].split("script-src", 1)[1].split(";")[0]
        assert "'unsafe-inline'" not in csp and "'unsafe-eval'" not in csp
        assert response.headers["Cache-Control"] == "no-store, private"


def test_all_resource_pages_and_forms(actors, signed_client):
    client = signed_client(actors["ops"])
    for slug, spec in RESOURCES.items():
        prefix = (
            "/console/admin/"
            if slug in {"jobs", "settings"}
            else "/console/config/"
            if spec.reference
            else "/console/"
        )
        assert client.get(prefix + slug, secure=True).status_code == 200, slug
        if slug not in {"jobs", "settings", "scorecards"}:
            expected = 403 if spec.read_only else 200
            assert client.get(prefix + slug + "?new=1", secure=True).status_code == expected, slug


def test_object_scope_and_coaching(actors, signed_client):
    from teamscorecard.scorecards.models import CoachingNote

    row = CoachingNote.objects.create(
        engineer=actors["employee"], author=actors["manager"], title="Private", date="2026-10-29"
    )
    own = signed_client(actors["engineer"])
    assert own.get(f"/analytics/engineer/{actors['employee'].pk}", secure=True).status_code == 200
    assert own.get(f"/analytics/engineer/{actors['outsider'].pk}", secure=True).status_code == 404
    assert (
        signed_client(actors["manager"])
        .get(f"/console/engineers/{actors['outsider'].pk}", secure=True)
        .status_code
        == 404
    )
    assert (
        signed_client(actors["leadership"]).get(f"/console/coaching/{row.pk}", secure=True).status_code == 403
    )


def test_anonymous_mfa_session_and_reauth(actors, signed_client):
    from allauth.mfa.models import Authenticator

    assert Client().get("/my", secure=True).status_code == 302
    ops = signed_client(actors["ops"], reauth=False)
    assert ops.get("/console/admin/users", secure=True).status_code == 302
    assert ops.post("/console/admin/users", {}, secure=True).status_code == 403
    Authenticator.objects.filter(user=actors["engineer"]).delete()
    assert signed_client(actors["engineer"]).get("/my", secure=True).headers["Location"] == "/accounts/2fa/"
