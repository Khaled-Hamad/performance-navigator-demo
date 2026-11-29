import hashlib
import json
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode

import pytest
from allauth.mfa.models import Authenticator
from cryptography.hazmat.primitives.asymmetric import ec
from django.test import Client
from django.urls import URLResolver, get_resolver, resolve
from django.utils import timezone
from fido2.cose import ES256
from fido2.utils import websafe_encode
from fido2.webauthn import (
    AttestationObject,
    AttestedCredentialData,
    AuthenticatorData,
    CollectedClientData,
)

from teamscorecard.accounts.models import ApiToken
from teamscorecard.accounts.services import token_hash
from teamscorecard.career.models import Certification, PromotionEvidence
from teamscorecard.console.resources import RESOURCES
from teamscorecard.core.models import AppSetting
from teamscorecard.daylog.models import DailyLog
from teamscorecard.jobs.models import JobRun, JobSetting
from teamscorecard.notify.models import ReminderLog
from teamscorecard.org.models import (
    CertTrack,
    KpiTarget,
    LadderRequirement,
    PublicHoliday,
    ShiftTemplate,
    Skill,
    SkillArea,
    Workload,
)
from teamscorecard.schedule.models import LeaveRequest, ScheduleDay
from teamscorecard.scorecards.models import CoachingNote, QualityScore
from teamscorecard.scorecards.services import snapshot
from teamscorecard.skills.models import SkillRating
from tests.acceptance import source_digest
from tests.conftest import EngineerFactory
from tests.http import response_body
from tests.permissions.test_url_matrix import ROUTES, expected

pytestmark = pytest.mark.django_db
ROLES = ("engineer", "manager", "ops", "leadership", "plain", "anonymous")
SCOPES = ("own", "same", "other")

# Account routes are tested with an established session, no pending login stage,
# an invalid public confirmation key, and no generated recovery codes.
AUTH_ROUTES = {
    "login/": ("/accounts/login/", 302, 200),
    "logout/": ("/accounts/logout/", 200, 302),
    "inactive/": ("/accounts/inactive/", 200, 200),
    "signup/": ("/accounts/signup/", 302, 200),
    "reauthenticate/": ("/accounts/reauthenticate/", 200, 302),
    "email/": ("/accounts/email/", 200, 302),
    "confirm-email/": ("/accounts/confirm-email/", 200, 200),
    "password/change/": ("/accounts/password/change/", 200, 302),
    "password/set/": ("/accounts/password/set/", 302, 302),
    "password/reset/": ("/accounts/password/reset/", 200, 200),
    "login/code/confirm/": ("/accounts/login/code/confirm/", 302, 302),
    r"^confirm-email/(?P<key>[-:\w]+)/$": ("/accounts/confirm-email/invalid-key/", 200, 200),
    "password/reset/key/done/": ("/accounts/password/reset/key/done/", 200, 200),
    r"^password/reset/key/(?P<uidb36>[0-9A-Za-z]+)-(?P<key>.+)/$": (
        "/accounts/password/reset/key/0-invalid-key/",
        200,
        200,
    ),
    "password/reset/done/": ("/accounts/password/reset/done/", 200, 200),
    "2fa/": ("/accounts/2fa/", 200, 302),
    "2fa/authenticate/": ("/accounts/2fa/authenticate/", 302, 302),
    "2fa/reauthenticate/": ("/accounts/2fa/reauthenticate/", 200, 302),
    "2fa/totp/activate/": ("/accounts/2fa/totp/activate/", 302, 302),
    "2fa/totp/deactivate/": ("/accounts/2fa/totp/deactivate/", 200, 302),
    "2fa/recovery-codes/": ("/accounts/2fa/recovery-codes/", 404, 302),
    "2fa/recovery-codes/generate/": ("/accounts/2fa/recovery-codes/generate/", 200, 302),
    "2fa/recovery-codes/download/": ("/accounts/2fa/recovery-codes/download/", 404, 302),
    "2fa/webauthn/": ("/accounts/2fa/webauthn/", 200, 302),
    "2fa/webauthn/add/": ("/accounts/2fa/webauthn/add/", 200, 302),
    "2fa/webauthn/reauthenticate/": ("/accounts/2fa/webauthn/reauthenticate/", 200, 302),
    "2fa/webauthn/keys/<int:pk>/remove/": ("/accounts/2fa/webauthn/keys/{key}/remove/", 200, 302),
    "2fa/webauthn/keys/<int:pk>/edit/": ("/accounts/2fa/webauthn/keys/{key}/edit/", 200, 302),
    "2fa/webauthn/login/": ("/accounts/2fa/webauthn/login/", 302, 302),
    "sessions/": ("/accounts/sessions/", 200, 302),
}

ANALYTICS_TABLES = {
    "overview": ("engineer", "summary", "utilization"),
    "time": ("engineer", "category-trends", "trends", "time-matrix", "pareto", "nonproductive"),
    "cases": ("engineer", "case-summary", "escalations", "backlog"),
    "data-quality": (
        "engineer",
        "quality-summary",
        "compliance-matrix",
        "reminder-trends",
        "outstanding",
        "anomalies",
    ),
    "schedule": ("summary", "matrix", "staffing", "leave"),
    "skills": ("summary", "matrix", "coverage", "gaps", "growth"),
    "engineer-360": ("engineer",),
    "certifications": ("engineer",),
}
ENGINEER_TABS = (
    "summary",
    "profile",
    "logs",
    "schedule",
    "skills",
    "leave",
    "scorecards",
    "coaching",
    "analytics",
    "career",
)


def discovered_leaves(patterns=None, prefix=""):
    for pattern in get_resolver().url_patterns if patterns is None else patterns:
        route = prefix + str(pattern.pattern)
        if isinstance(pattern, URLResolver):
            yield from discovered_leaves(pattern.url_patterns, route)
        else:
            yield route, pattern.callback


@pytest.fixture
def inventory(request):
    rows = []
    failures = request.session.testsfailed
    yield rows
    if request.session.testsfailed == failures:
        destination = Path("artifacts") / "permission-inventory"
        destination.mkdir(parents=True, exist_ok=True)
        name = request.node.name.replace("/", "_")
        (destination / f"{name}.json").write_text(
            json.dumps(
                {
                    "test": request.node.nodeid,
                    "source_sha256": source_digest(),
                    "routes": sorted(route for route, _ in discovered_leaves()),
                    "resources": sorted(RESOURCES),
                    "checks": rows,
                },
                indent=2,
            ),
            encoding="utf-8",
        )


def public_key_fixture(user):
    credential_id = str(user.pk).encode()
    key = ES256.from_cryptography_key(ec.generate_private_key(ec.SECP256R1()).public_key())
    credential = AttestedCredentialData.create(bytes(16), credential_id, key)
    auth_data = AuthenticatorData.create(
        hashlib.sha256(b"testserver").digest(),
        AuthenticatorData.FLAG.UP | AuthenticatorData.FLAG.AT,
        0,
        credential,
    )
    attestation = AttestationObject.create("none", auth_data, {})
    client_data = CollectedClientData.create(
        type="webauthn.create", challenge=b"fixture", origin="https://testserver"
    )
    data = {
        "name": "Generated test public key",
        "credential": {
            "id": websafe_encode(credential_id),
            "rawId": websafe_encode(credential_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": websafe_encode(bytes(client_data)),
                "attestationObject": websafe_encode(bytes(attestation)),
            },
        },
    }
    row = Authenticator.objects.filter(user=user, type="webauthn").first()
    if row:
        row.data = data
        row.save()
        return row
    return Authenticator.objects.create(user=user, type="webauthn", data=data)


@pytest.fixture
def surfaces(actors):
    from datetime import time as clock

    for role in ("ops", "leadership"):
        EngineerFactory(user=actors[role], team=actors["team"])
    assert not hasattr(actors["plain"], "engineer")
    keys = {role: public_key_fixture(actors[role]) for role in (*ROLES[:-1], "peer", "other")}
    today = timezone.now().date()
    AppSetting.objects.update_or_create(
        key="worker_heartbeat", defaults={"value": timezone.now().isoformat()}
    )
    area = SkillArea.objects.create(name="Surface area")
    skill = Skill.objects.create(name="Surface skill", area=area)
    track = CertTrack.objects.create(name="Surface track")
    reference = {
        "teams": actors["team"],
        "categories": actors["category"],
        "roles": actors["employee"].job_role,
        "areas": area,
        "skills": skill,
        "tracks": track,
        "workloads": Workload.objects.create(name="Surface workload"),
        "shifts": ShiftTemplate.objects.create(name="Surface shift", start=clock(8), end=clock(16), hours=8),
        "holidays": PublicHoliday.objects.create(
            name="Surface holiday", date=date(2026, 12, 1), office="Cairo"
        ),
        "targets": KpiTarget.objects.create(
            name="Surface target",
            kpi="cases_resolved",
            scope="team",
            team=actors["team"],
            target=100,
            amber=90,
            red=80,
            direction="higher_is_better",
        ),
        "ladder": LadderRequirement.objects.create(
            name="Surface requirement", level="l2", evidence_type="mentoring"
        ),
        "settings": AppSetting.objects.get(key="worker_heartbeat"),
        "jobs": JobSetting.objects.get_or_create(job_code="F1")[0],
    }
    records = {}
    people = (
        actors["employee"],
        actors["peer_profile"],
        actors["manager_profile"],
        actors["ops"].engineer,
        actors["leadership"].engineer,
        actors["outsider"],
    )
    for person in people:
        rows = {
            **reference,
            "engineers": person,
            "logs": DailyLog.objects.create(engineer=person, log_date=today),
            "leave": LeaveRequest.objects.create(
                engineer=person,
                start_date=today,
                end_date=today,
                leave_type="sick",
                decision_comment="Private fixture reason",
            ),
            "quality-scores": QualityScore.objects.create(engineer=person, month=today.replace(day=1)),
            "coaching": CoachingNote.objects.create(
                engineer=person,
                author=actors["manager"],
                date=today,
                title="Private fixture",
                summary="Unshared fixture coaching",
                shared_with_engineer=False,
            ),
            "certifications": Certification.objects.create(
                engineer=person, exam_code="SURFACE", title="Surface credential", tier="other", track=track
            ),
            "evidence": PromotionEvidence.objects.create(
                engineer=person,
                target_level="l2",
                evidence_type="mentoring",
                cycle="2026-H2",
                description="Surface evidence",
            ),
            "scorecards": snapshot([person], date(2026, 10, 25))[0],
            "reminders": ReminderLog.objects.create(
                engineer=person, date=today, reminder_type="daily", channel="email", result="sent"
            ),
            "skill-ratings": SkillRating.objects.create(engineer=person, skill=skill),
            "schedule-days": ScheduleDay.objects.create(
                engineer=person,
                date=today,
                availability="sick_leave",
                planned_hours=8,
                notes="Private fixture reason",
            ),
        }
        records[person.pk] = rows
    assert set(RESOURCES) == set(reference) | {
        "engineers",
        "quality-scores",
        "coaching",
        "certifications",
        "evidence",
        "scorecards",
        "reminders",
        "skill-ratings",
        "schedule-days",
    }
    run = JobRun.objects.create(job_code="F1", team=actors["team"], run_date=today, slot="surface")
    return {"records": records, "keys": keys, "today": today, "job_run": run}


def scope_people(actors, role):
    own = getattr(actors.get(role), "engineer", None)
    return (
        ("own", own or actors["employee"], own is not None),
        ("same", actors["peer_profile"] if role == "engineer" else actors["employee"], True),
        ("other", actors["outsider"], True),
    )


def check(client, path, status, inventory, role, scope, variant="page", applicable=True, **kwargs):
    response = client.get(path, secure=True, **kwargs)
    assert response.status_code == status, (role, scope, variant, path, status, response.status_code)
    csp = response["Content-Security-Policy"]
    script = next(directive for directive in csp.split(";") if directive.strip().startswith("script-src "))
    assert "'unsafe-inline'" not in script and "'unsafe-eval'" not in script
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Referrer-Policy"] == "same-origin"
    body = response_body(response)
    if status == 200 and path.startswith("/api/v1/"):
        assert b"Private fixture reason" not in body and b"sick_leave" not in body
    if status == 200 and "format=csv" in path:
        assert response["Content-Type"].startswith("text/csv")
    inventory.append(
        {
            "path": path,
            "role": role,
            "scope": scope,
            "scope_applicable": applicable,
            "variant": variant,
            "method": "GET",
            "expected": status,
            "actual": response.status_code,
            "bytes": len(body),
            "security_headers": True,
        }
    )
    return response


def application_expected(capability, role, scope, path, linked):
    if role == "anonymous":
        return (
            expected(capability, role, scope)
            if capability == "health"
            else (200 if path.startswith(("/accounts/", "/manifest.", "/sw.js", "/offline")) else 302)
        )
    if not linked:
        if path == "/":
            return 200
        if path.startswith(("/my/log", "/my/scorecard", "/my/leave", "/my/skills", "/my/growth")):
            return 405 if capability == "post-only" else 404
        if capability == "own-object":
            return 404
        if capability == "analytics-object":
            return 404
    return expected(capability, role, scope)


@pytest.mark.parametrize("role", ROLES)
def test_recursive_page_partial_export_and_api_inventory(actors, surfaces, signed_client, role, inventory):
    discovered = dict(discovered_leaves())
    declared = (
        set(ROUTES)
        | {"accounts/" + route for route in AUTH_ROUTES}
        | {
            "api/v1/scorecard/<engineer_id>",
            "api/v1/",
        }
    )
    assert set(discovered) == declared, "A new URL requires explicit state and permission expectations."
    client = Client() if role == "anonymous" else signed_client(actors[role])
    linked = role not in {"plain", "anonymous"}
    for scope, person, applicable in scope_people(actors, role):
        rows = surfaces["records"][person.pk]
        context = {
            "person": person.pk,
            "log": rows["logs"].pk,
            "leave": rows["leave"].pk,
            "cert": rows["certifications"].pk,
            "quality": rows["quality-scores"].pk,
            "job_role": person.job_role_id,
            "job": rows["jobs"].pk,
            "job_run": surfaces["job_run"].pk,
            "date": surfaces["today"],
        }
        for _pattern, (template, capability) in ROUTES.items():
            path = template.format(**context)
            status = application_expected(capability, role, scope, path, linked)
            check(client, path, status, inventory, role, scope, applicable=applicable)
            if not path.startswith(("/accounts/", "/healthz", "/readyz", "/sw.js", "/manifest.")):
                check(
                    client,
                    path,
                    status,
                    inventory,
                    role,
                    scope,
                    "htmx",
                    applicable,
                    HTTP_HX_REQUEST="true",
                )
        for route, (template, signed, anonymous) in AUTH_ROUTES.items():
            key_role = (
                role
                if scope == "own" and role != "anonymous"
                else (
                    "peer"
                    if scope == "same" and role == "engineer"
                    else "other"
                    if scope == "other"
                    else "engineer"
                )
            )
            path = template.format(key=surfaces["keys"][key_role].pk)
            status = anonymous if role == "anonymous" else signed
            if "<int:pk>" in route and role != "anonymous" and scope != "own":
                status = 404
            check(client, path, status, inventory, role, scope, "account", applicable)
        check(client, "/api/v1/", 404, inventory, role, scope, "api-root", applicable)
        check(
            client,
            f"/api/v1/scorecard/{person.pk}?start=2026-10-25&end=2026-10-31",
            401,
            inventory,
            role,
            scope,
            "cookie-without-bearer",
            applicable,
        )


@pytest.mark.parametrize("role", ROLES)
def test_resource_alias_tab_and_export_inventory(actors, surfaces, signed_client, role, inventory):
    client = Client() if role == "anonymous" else signed_client(actors[role])
    analyst = role in {"manager", "ops", "leadership"}
    for scope, person, applicable in scope_people(actors, role):
        for slug, spec in RESOURCES.items():
            row = surfaces["records"][person.pk][slug]
            for prefix in ("/console", "/console/config", "/console/admin"):
                readable = (
                    role == "ops"
                    if prefix == "/console/admin" or slug in {"settings", "jobs"}
                    else role != "anonymous"
                    if spec.reference
                    else role in {"manager", "ops"}
                    if slug == "coaching"
                    else analyst
                )
                status = 302 if role == "anonymous" else 200 if readable else 403
                list_path = f"{prefix}/{slug}"
                # /console/skills has an explicit matrix route before the generic alias.
                if list_path == "/console/skills":
                    status = 302 if role == "anonymous" else 200 if analyst else 403
                for suffix in ("",) if list_path == "/console/skills" else ("", "?format=csv"):
                    check(
                        client,
                        list_path + suffix,
                        status,
                        inventory,
                        role,
                        scope,
                        "resource-list",
                        applicable and not spec.reference,
                    )
                object_status = status
                if readable and not spec.reference and role == "manager" and scope == "other":
                    object_status = 404
                if list_path == "/console/skills":
                    object_status = 302 if role == "anonymous" else 200
                for query in ("", "?record_tab=history"):
                    path = f"{list_path}/{row.pk}" + query
                    if slug == "engineers" and prefix == "/console":
                        path += "&tab=profile" if query else "?tab=profile"
                    check(
                        client,
                        path,
                        object_status,
                        inventory,
                        role,
                        scope,
                        "resource-record",
                        applicable and not spec.reference,
                    )
        detail_status = application_expected(
            "console-object", role, scope, "/console/engineers", role not in {"plain", "anonymous"}
        )
        for tab in ENGINEER_TABS:
            status = 403 if role == "leadership" and tab == "coaching" else detail_status
            if tab == "analytics" and status == 200:
                status = 302
            check(
                client,
                f"/console/engineers/{person.pk}?tab={tab}",
                status,
                inventory,
                role,
                scope,
                "engineer-tab",
                applicable,
            )
        for kind, slug in (("certification", "certifications"), ("evidence", "evidence")):
            status = 302 if role == "anonymous" else 200 if role != "plain" else 404
            check(client, f"/my/growth/{kind}", status, inventory, role, scope, "career-create", applicable)
            status = 302 if role == "anonymous" else 200 if scope == "own" and role != "plain" else 404
            check(
                client,
                f"/my/growth/{kind}/{surfaces['records'][person.pk][slug].pk}",
                status,
                inventory,
                role,
                scope,
                "career-record",
                applicable,
            )
        for page, tables in ANALYTICS_TABLES.items():
            status = 302 if role == "anonymous" else 200 if analyst else 403
            if page == "engineer-360" and role != "anonymous":
                status = 200
            base = "/analytics" if page == "overview" else f"/analytics/{page}"
            check(client, base, status, inventory, role, scope, "analytics-page", applicable)
            for table in tables:
                path = base + "?" + urlencode({"format": "csv", "table": table, "engineer": person.pk})
                table_status = status
                visible = (
                    role in {"ops", "leadership"}
                    or role == "manager"
                    and scope != "other"
                    or role == "engineer"
                    and scope == "own"
                )
                if status == 200 and page not in {"schedule", "skills"} and not visible:
                    table_status = 400
                check(client, path, table_status, inventory, role, scope, "analytics-table", applicable)


def unsafe_methods(callback):
    view_class = getattr(callback, "view_class", None)
    if view_class:
        return {
            method.upper()
            for method in ("post", "put", "patch", "delete")
            if callable(getattr(view_class, method, None))
        }
    current = callback
    while current:
        for cell in getattr(current, "__closure__", ()) or ():
            value = cell.cell_contents
            if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
                methods = set(value) & {"POST", "PUT", "PATCH", "DELETE"}
                if methods:
                    return methods
        current = getattr(current, "__wrapped__", None)
    return set()


def test_every_unsafe_leaf_and_resource_alias_requires_csrf(
    actors, surfaces, settings, monkeypatch, inventory
):
    from unittest.mock import Mock

    from django.db import transaction
    from django.middleware import csrf

    failure = Mock(wraps=csrf._get_failure_view())
    monkeypatch.setattr(csrf, "_get_failure_view", lambda: failure)
    client = Client(enforce_csrf_checks=True)
    client.force_login(actors["ops"], backend="django.contrib.auth.backends.ModelBackend")
    session = client.session
    session["account_authentication_methods"] = [
        {"method": "password", "at": time.time(), "reauthenticated": True}
    ]
    session.save()
    response = client.get("/my/log", secure=True)
    assert response.status_code == 200 and settings.CSRF_COOKIE_NAME in client.cookies
    person = actors["employee"]
    rows = surfaces["records"][person.pk]
    context = {
        "person": person.pk,
        "log": rows["logs"].pk,
        "leave": rows["leave"].pk,
        "cert": rows["certifications"].pk,
        "quality": rows["quality-scores"].pk,
        "job_role": person.job_role_id,
        "job": rows["jobs"].pk,
        "job_run": surfaces["job_run"].pk,
        "date": surfaces["today"],
    }
    targets = {}
    for route, callback in discovered_leaves():
        methods = unsafe_methods(callback)
        if not methods:
            continue
        if route.startswith("accounts/") and route != "accounts/invitation/<str:token>":
            path = AUTH_ROUTES[route.removeprefix("accounts/")][0].format(key=surfaces["keys"]["ops"].pk)
        else:
            path = ROUTES[route][0].format(**context)
        targets[path] = methods
    for slug in RESOURCES:
        for prefix in ("/console", "/console/config", "/console/admin"):
            targets[f"{prefix}/{slug}"] = {"POST"}
            targets[f"{prefix}/{slug}/{rows[slug].pk}"] = {"POST"}
    assert "/my/log" in targets and "/accounts/login/" in targets and "/assistant" in targets
    before = {slug: row.version for slug, row in rows.items()}
    for path, methods in sorted(targets.items()):
        assert not getattr(resolve(path.split("?")[0]).func, "csrf_exempt", False)
        for method in sorted(methods):
            for token in ("missing", "invalid"):
                response = client.generic(
                    method,
                    path,
                    data=b"action=approve&validated_level=4&status=accepted",
                    content_type="application/x-www-form-urlencoded",
                    secure=True,
                    HTTP_ORIGIN="https://testserver",
                    **({"HTTP_X_CSRFTOKEN": "invalid"} if token == "invalid" else {}),
                )
                assert response.status_code == 403, (method, path, token, response.status_code)
                assert failure.called
                failure.reset_mock()
                inventory.append(
                    {
                        "path": path,
                        "method": method,
                        "control": "csrf-" + token,
                        "role": "ops",
                        "expected": 403,
                        "actual": response.status_code,
                    }
                )
    for slug, row in rows.items():
        row.refresh_from_db()
        assert row.version == before[slug]
    for path, methods in sorted(targets.items()):
        for method in sorted(methods):
            positive = Client(enforce_csrf_checks=True)
            positive.force_login(actors["ops"], backend="django.contrib.auth.backends.ModelBackend")
            session = positive.session
            session["account_authentication_methods"] = [
                {"method": "password", "at": time.time(), "reauthenticated": True}
            ]
            session.save()
            positive.cookies[settings.CSRF_COOKIE_NAME] = client.cookies[settings.CSRF_COOKIE_NAME].value
            with transaction.atomic():
                response = positive.generic(
                    method,
                    path,
                    data=b"",
                    content_type="application/x-www-form-urlencoded",
                    secure=True,
                    HTTP_ORIGIN="https://testserver",
                    HTTP_X_CSRFTOKEN=positive.cookies[settings.CSRF_COOKIE_NAME].value,
                )
                assert not failure.called, (method, path, response.status_code)
                response_body(response)
                inventory.append(
                    {
                        "path": path,
                        "method": method,
                        "control": "csrf-valid",
                        "role": "ops",
                        "expected": "view reached without CSRF rejection",
                        "actual": response.status_code,
                        "csrf_rejected": failure.called,
                    }
                )
                transaction.set_rollback(True)


@pytest.mark.parametrize("role", ROLES)
def test_bearer_api_scope_and_cookie_independence(actors, surfaces, signed_client, role, inventory):
    import secrets

    user = actors["engineer"] if role == "anonymous" else actors[role]
    raw = secrets.token_urlsafe(40)
    token = ApiToken.objects.create(
        user=user,
        name="Generated fixture",
        token_hash=token_hash(raw),
        scopes=["scorecard:read"],
        expires_at=timezone.now() + timedelta(days=1),
    )
    client = Client() if role == "anonymous" else signed_client(actors[role])
    for scope, person, applicable in scope_people(actors, role):
        visible = (
            role in {"ops", "leadership"}
            or role == "manager"
            and scope != "other"
            or role in {"engineer", "anonymous"}
            and person.user_id == user.pk
        )
        path = f"/api/v1/scorecard/{person.pk}?start=2026-10-25&end=2026-10-31"
        response = check(
            client,
            path,
            200 if visible else 404,
            inventory,
            role,
            scope,
            "bearer",
            applicable,
            HTTP_AUTHORIZATION="Bearer " + raw,
        )
        assert b"Private fixture reason" not in response_body(response)
        assert b"Unshared fixture coaching" not in response_body(response)
        token.scopes = []
        token.save()
        check(
            client,
            path,
            403,
            inventory,
            role,
            scope,
            "bearer-missing-scope",
            applicable,
            HTTP_AUTHORIZATION="Bearer " + raw,
        )

        token.scopes = ["scorecard:read"]
        token.save()
    token.revoked_at = timezone.now()
    token.save()
    check(
        client,
        path,
        401,
        inventory,
        role,
        scope,
        "bearer-revoked",
        applicable,
        HTTP_AUTHORIZATION="Bearer " + raw,
    )


@pytest.mark.parametrize("role", ROLES)
def test_all_native_list_status_tabs_modes_and_exports(actors, surfaces, signed_client, role, inventory):
    from teamscorecard.analytics.views import PAGES
    from teamscorecard.rules.operations import LOG_VIEWS, PLANNER_VIEWS

    assert set(ANALYTICS_TABLES) == set(PAGES)
    client = Client() if role == "anonymous" else signed_client(actors[role])
    analyst = role in {"manager", "ops", "leadership"}
    reviewer = role in {"manager", "ops"}
    status = 302 if role == "anonymous" else 200 if analyst else 403
    review_status = 302 if role == "anonymous" else 200 if reviewer else 403
    variants = [
        *[("/console/logs", {"view": value}) for value, _ in LOG_VIEWS],
        *[("/console/leave", {"view": value}) for value in ("pending", "upcoming", "year")],
        *[("/console/schedule", {"view": value}) for value, _ in PLANNER_VIEWS],
        *[
            (path, {"mode": value})
            for path in ("/skills/matrix", "/console/skills")
            for value in ("validated", "self", "gap", "pending")
        ],
        *[("/console", {"format": "csv", "table": value}) for value in ("hours", "availability")],
    ]
    for scope, person, applicable in scope_people(actors, role):
        for base, query in variants:
            for csv in (False,) if base in {"/skills/matrix", "/console/skills"} else (False, True):
                scoped = (
                    {"engineer": person.pk}
                    if base in {"/skills/matrix", "/console/skills"}
                    else {"team": person.team_id}
                )
                params = {**query, **scoped, **({"format": "csv"} if csv else {})}
                scoped_status = 400 if status == 200 and role == "manager" and scope == "other" else status
                check(
                    client,
                    base + "?" + urlencode(params),
                    scoped_status,
                    inventory,
                    role,
                    scope,
                    "native-view-csv" if csv else "native-view",
                    applicable,
                )
        for tab in ("logs", "leave"):
            for view in ("all", "needs", "clean"):
                check(
                    client,
                    "/review?" + urlencode({"tab": tab, "view": view}),
                    review_status,
                    inventory,
                    role,
                    scope,
                    "review-tab-view",
                    applicable,
                )
        for slug, spec in RESOURCES.items():
            names = {field.name for field in spec.model._meta.fields}
            presets = {
                "scorecards": ("last_week", "watch"),
                "quality-scores": ("active", "six_months"),
                "coaching": ("mine", "follow_up"),
                "holidays": ("upcoming", "all"),
                "reminders": ("last_seven", "all"),
                "skill-ratings": ("pending", "gaps", "critical", "all"),
            }.get(
                slug,
                ("all",) + (("active", "inactive") if "is_active" in names or "engineer" in names else ()),
            )
            for prefix in ("/console", "/console/config", "/console/admin"):
                path = f"{prefix}/{slug}"
                if path == "/console/skills":
                    continue
                readable = (
                    role == "ops"
                    if prefix == "/console/admin" or slug in {"settings", "jobs"}
                    else role != "anonymous"
                    if spec.reference
                    else reviewer
                    if slug == "coaching"
                    else analyst
                )
                expected_status = 302 if role == "anonymous" else 200 if readable else 403
                for view in presets:
                    for csv in (False, True):
                        query = {"view": view, **({"format": "csv"} if csv else {})}
                        response = check(
                            client,
                            path + "?" + urlencode(query),
                            expected_status,
                            inventory,
                            role,
                            scope,
                            "resource-native-view",
                            applicable,
                        )
                        if expected_status == 200 and not csv:
                            field = response.context["filters"].fields["view"]
                            assert {value for value, _ in field.choices} == set(presets)
