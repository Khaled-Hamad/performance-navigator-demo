from datetime import date
from html.parser import HTMLParser

import pytest
from django.test import Client

from teamscorecard.scorecards.models import CoachingNote

pytestmark = pytest.mark.django_db


class WorkspaceLinks(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.nav = None
        self.desktop = {}
        self.mobile = {}
        self.feed(content.decode())

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "nav":
            self.nav = attrs.get("aria-label")
        if tag == "a" and self.nav in {"Main navigation", "Mobile navigation"}:
            links = self.desktop if self.nav == "Main navigation" else self.mobile
            links[attrs["href"]] = attrs.get("aria-current")

    def handle_endtag(self, tag):
        if tag == "nav":
            self.nav = None


@pytest.mark.parametrize(
    ("role", "included", "excluded"),
    [
        (
            "engineer",
            {"/my", "/my/log", "/my/scorecard", "/my/leave", "/team/schedule", "/directory"},
            {"/console", "/review", "/console/coaching", "/analytics/overview", "/console/admin/users"},
        ),
        (
            "manager",
            {"/my", "/console", "/review", "/console/coaching", "/analytics/overview"},
            {"/console/admin/users"},
        ),
        (
            "leadership",
            {"/console", "/team/schedule", "/analytics/overview", "/directory"},
            {"/my", "/my/log", "/my/scorecard", "/review", "/console/coaching", "/console/admin/users"},
        ),
        (
            "ops",
            {"/console", "/review", "/console/admin/users", "/console/admin/readiness"},
            {"/my/log", "/my/scorecard", "/my/growth"},
        ),
        (
            "plain",
            {"/team/schedule", "/directory", "/my/settings"},
            {"/my", "/my/log", "/my/growth", "/console", "/review", "/assistant"},
        ),
    ],
)
def test_workspace_navigation_matches_role_and_profile(actors, signed_client, role, included, excluded):
    response = signed_client(actors[role]).get("/my/settings", secure=True)
    assert response.status_code == 200
    links = WorkspaceLinks(response.content)
    assert included <= links.desktop.keys()
    assert not excluded.intersection(links.desktop.keys() | links.mobile.keys())
    if role == "manager":
        assert {"/console", "/review", "/my", "/my/log"} <= links.mobile.keys()
    for menu in (links.desktop, links.mobile):
        assert menu["/my/settings"] == "page"
        assert [href for href, current in menu.items() if current == "page"] == ["/my/settings"]
    assert response.headers["Cache-Control"] == "no-store, private"


def test_account_screens_do_not_include_workspace_navigation(actors, signed_client):
    login = Client().get("/accounts/login/", secure=True)
    assert login.status_code == 200
    assert b"Private workspace" in login.content
    assert b'id="mfa_login"' in login.content
    assert b'action="/accounts/2fa/webauthn/login/"' in login.content
    account = signed_client(actors["ops"]).get("/accounts/2fa/", secure=True)
    assert account.status_code == 200
    assert b'class="auth-layout"' in account.content
    for response in (login, account):
        assert not WorkspaceLinks(response.content).desktop
        assert not WorkspaceLinks(response.content).mobile
        assert "'unsafe-inline'" not in response.headers["Content-Security-Policy"]


def test_personal_growth_displays_only_own_explicitly_shared_check_ins(actors, signed_client):
    for engineer, title, shared in (
        (actors["employee"], "Own shared fictional check-in", True),
        (actors["employee"], "Own confidential fictional note", False),
        (actors["peer_profile"], "Same-team fictional peer note", True),
        (actors["outsider"], "Other-team fictional note", True),
    ):
        CoachingNote.objects.create(
            engineer=engineer,
            author=actors["manager"],
            date=date(2026, 10, 29),
            title=title,
            type="one_on_one",
            summary="One shared example <b>not markup</b>.",
            agreed_actions="Review the next handoff.",
            shared_with_engineer=shared,
        )
    response = signed_client(actors["engineer"]).get("/my/growth", secure=True)
    assert response.status_code == 200
    assert b"Own shared fictional check-in" in response.content
    assert b"Review the next handoff." in response.content
    assert b"&lt;b&gt;not markup&lt;/b&gt;" in response.content
    for text in (b"confidential fictional", b"fictional peer note", b"Other-team fictional note"):
        assert text not in response.content
