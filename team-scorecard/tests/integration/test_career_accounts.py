import time
from datetime import date, timedelta

import pytest
import time_machine
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.middleware import SessionMiddleware
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.test import RequestFactory
from django.utils import timezone

from teamscorecard.accounts.middleware import AccessGate
from teamscorecard.accounts.models import Invitation, SecurityEvent
from teamscorecard.accounts.services import accept_invitation, issue_invitation, revoke_sessions
from teamscorecard.career.models import Certification, PromotionEvidence
from teamscorecard.career.services import accept_evidence, panel_pack
from teamscorecard.core.models import AppSetting
from teamscorecard.daylog.services import StaleRecord
from teamscorecard.org.models import CertTrack, LadderRequirement
from teamscorecard.scorecards.models import WeeklyScorecard

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "path", ["/healthz", "/readyz", "/manifest.webmanifest", "/sw.js", "/offline", "/static/fixture.css"]
)
def test_public_asset_cannot_overwrite_concurrent_mfa_session(actors, path, settings):
    user = actors["engineer"]
    last_seen = time.time() - 120
    session = SessionStore()
    session.update(
        {"tsc_started": last_seen, "tsc_seen": last_seen, "security_version": user.security_version}
    )
    session.save()
    request = RequestFactory().get(path, HTTP_COOKIE=f"{settings.SESSION_COOKIE_NAME}={session.session_key}")
    request.user = user
    middleware = SessionMiddleware(lambda request: HttpResponse())
    middleware.process_request(request)
    assert request.session["tsc_seen"] == last_seen

    def concurrent_activation(request):
        activation = SessionStore(session_key=session.session_key)
        activation["mfa.totp.secret"] = "FICTIONAL-ENROLLMENT-STATE"
        activation.save()
        return HttpResponse()

    response = AccessGate(concurrent_activation)(request)
    middleware.process_response(request, response)
    persisted = SessionStore(session_key=session.session_key)
    assert persisted.get("mfa.totp.secret") == "FICTIONAL-ENROLLMENT-STATE"
    assert persisted["tsc_seen"] == last_seen
    assert not request.session.modified


def test_late_service_worker_response_does_not_clear_rotated_session(actors, signed_client, settings):
    client = signed_client(actors["engineer"])
    session = client.session
    original_key = session.session_key
    session.cycle_key()
    assert session.session_key != original_key

    # The worker request was sent before the browser received the new cookie.
    response = client.get("/sw.js", secure=True)
    assert response.status_code == 200
    assert settings.SESSION_COOKIE_NAME not in response.cookies

    client.cookies[settings.SESSION_COOKIE_NAME] = session.session_key
    assert client.get("/my", secure=True).status_code == 200


@pytest.mark.parametrize("expired", ["idle", "absolute", "revoked"])
def test_account_routes_still_enforce_session_limits(actors, signed_client, settings, expired):
    client = signed_client(actors["engineer"])
    now = time.time()
    session = client.session
    session["tsc_started"] = now
    session["tsc_seen"] = now
    session["security_version"] = actors["engineer"].security_version
    if expired == "idle":
        session["tsc_seen"] -= settings.SESSION_IDLE_MINUTES * 60 + 1
    elif expired == "absolute":
        session["tsc_started"] -= settings.SESSION_MAX_HOURS * 3600 + 1
    else:
        session["security_version"] -= 1
    session.save()
    response = client.get("/accounts/2fa/", secure=True)
    assert response.status_code == 302 and response.url == settings.LOGIN_URL
    assert "_auth_user_id" not in client.session


def test_invitation_lifecycle_profile_link_pilot_and_single_use(actors):
    profile = actors["employee"]
    profile.user = None
    profile.email = "invitee@example.com"
    profile.save()
    row, token = issue_invitation(profile.email, ["engineer", "team_manager"], actors["ops"])
    AppSetting.objects.create(key="pilot_invitation_id", value=str(row.pk))
    with pytest.raises(ValidationError):
        accept_invitation(token, "Fictional invited colleague", "weak")
    user = accept_invitation(token, "Fictional invited colleague", "Fictional-only-x7#v9Qp2!")
    assert user.check_password("Fictional-only-x7#v9Qp2!")
    assert user.emailaddress_set.get().verified
    profile.refresh_from_db()
    actors["team"].refresh_from_db()
    assert profile.user == user and actors["team"].manager == user
    assert set(user.groups.values_list("name", flat=True)) == {"engineer", "team_manager"}
    assert SecurityEvent.objects.filter(event="invitation_accepted", user=user).exists()
    for bad in (token, "unknown"):
        with pytest.raises(ValidationError, match="invalid or has expired"):
            accept_invitation(bad, "Fictional colleague", "Fictional-only-x7#v9Qp2!")
    for roles in ([], ["unrecognized"]):
        with pytest.raises(ValidationError, match="valid roles"):
            issue_invitation("another@example.com", roles)
    with pytest.raises(ValidationError, match="already has an account"):
        issue_invitation(user.email, ["engineer"])
    for field in ("expires_at", "revoked_at"):
        other, raw = issue_invitation(f"{field}@example.com", ["engineer"])
        setattr(other, field, timezone.now() - timedelta(seconds=1))
        other.save()
        with pytest.raises(ValidationError):
            accept_invitation(raw, "Fictional colleague", "Fictional-only-x7#v9Qp2!")
    before = user.security_version
    revoke_sessions(user)
    assert (
        user.security_version == before + 1 and Invitation.objects.filter(accepted_at__isnull=False).exists()
    )


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_evidence_acceptance_filters_panel_pack_and_anti_self_review(actors, signed_client):
    engineer, reviewer = actors["employee"], actors["manager"]
    requirement = LadderRequirement.objects.create(
        name="Fictional impact", level="l2", evidence_type="coaching", mandatory=True
    )
    row = PromotionEvidence.objects.create(
        engineer=engineer,
        requirement=requirement,
        target_level="l2",
        evidence_type="coaching",
        cycle="2026-H2",
        description="Fictional mentoring impact",
        status="submitted",
    )
    Certification.objects.create(
        engineer=engineer,
        exam_code="TEST-001",
        title="Fictional certificate",
        tier="other",
        track=CertTrack.objects.create(name="Fictional track"),
        status="earned",
    )
    WeeklyScorecard.objects.create(
        engineer=engineer,
        week_start=date(2026, 10, 18),
        week_end=date(2026, 10, 24),
        engine_version="test",
        computed_at=timezone.now(),
        overall_status="on_track",
    )
    with pytest.raises(PermissionDenied):
        accept_evidence(engineer.user, row.pk, row.version, True)
    row = accept_evidence(reviewer, row.pk, row.version, True)
    assert row.status == "accepted" and row.reviewed_by == reviewer and row.reviewed_on == date(2026, 10, 29)
    with pytest.raises(StaleRecord):
        accept_evidence(reviewer, row.pk, row.version - 1, True)
    row = accept_evidence(reviewer, row.pk, row.version, False)
    assert row.status == "not_accepted"
    row = accept_evidence(reviewer, row.pk, row.version, True)
    pack = panel_pack(reviewer, engineer, date(2026, 11, 5))
    assert not pack.shared_with_engineer and "Readiness: 100" in pack.summary
    assert "Fictional impact" in pack.summary and "Fictional mentoring impact" in pack.summary
    assert "T-shape:" in pack.summary and "Track record:" in pack.summary
    assert panel_pack(reviewer, engineer, date(2026, 11, 6), True).pk == pack.pk
    pack.refresh_from_db()
    assert pack.shared_with_engineer
    with pytest.raises(PermissionDenied):
        panel_pack(reviewer, actors["manager_profile"], date(2026, 11, 5))
    client = signed_client(reviewer)
    assert client.get("/console/promotion", {"team": actors["team"].pk}, secure=True).status_code == 200
    assert client.get("/console/promotion", {"cycle": "invalid"}, secure=True).status_code == 400
    assert client.get("/my/growth", secure=True).status_code == 200
    assert (
        client.post(
            "/console/promotion",
            {"action": "accept", "evidence": row.pk, "version": row.version},
            secure=True,
        ).status_code
        == 302
    )
    assert (
        client.post(
            "/console/promotion",
            {"action": "accept", "evidence": row.pk, "version": row.version},
            secure=True,
        ).status_code
        == 409
    )
    assert client.post("/console/promotion", {"action": "accept"}, secure=True).status_code == 400
    assert (
        client.post(
            "/console/promotion", {"engineer": engineer.pk, "panel_date": "2026-11-05"}, secure=True
        ).status_code
        == 302
    )
    assert client.post("/console/promotion", {}, secure=True).status_code == 400
    PromotionEvidence.objects.bulk_create(
        [
            PromotionEvidence(
                engineer=engineer,
                target_level="l2",
                evidence_type="coaching",
                cycle="2026-H2",
                description="x" * 2000,
            )
            for _ in range(11)
        ]
    )
    with pytest.raises(ValidationError, match="20,000"):
        panel_pack(reviewer, engineer, date(2026, 11, 5))
    assert (
        client.post(
            "/console/promotion", {"engineer": engineer.pk, "panel_date": "2026-11-05"}, secure=True
        ).status_code
        == 400
    )
