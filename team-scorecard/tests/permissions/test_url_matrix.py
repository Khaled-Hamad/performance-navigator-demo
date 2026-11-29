from uuid import uuid4

import pytest
from django.urls import URLPattern, get_resolver
from django.utils import timezone

from teamscorecard.career.models import Certification, PromotionEvidence
from teamscorecard.core.models import AppSetting
from teamscorecard.daylog.models import DailyLog
from teamscorecard.jobs.models import JobRun, JobSetting
from teamscorecard.org.models import CertTrack
from teamscorecard.schedule.models import LeaveRequest
from teamscorecard.scorecards.models import QualityScore
from tests.conftest import EngineerFactory

pytestmark = pytest.mark.django_db


def existing_form_payload(response, version):
    assert response.status_code == 200
    form = response.context["form"]
    return {
        **{name: value for name, value in form.initial.items() if value is not None},
        "version": version,
    }


@pytest.mark.parametrize("prefix", ["/console", "/console/config", "/console/admin"])
def test_ops_reference_alias_updates_are_versioned_audited_and_reject_stale_writes(
    actors, signed_client, prefix
):
    from datetime import date, time

    from teamscorecard.accounts.models import SecurityEvent
    from teamscorecard.org.models import (
        KpiTarget,
        LadderRequirement,
        PublicHoliday,
        ShiftTemplate,
        Skill,
        SkillArea,
        Workload,
    )

    area = SkillArea.objects.create(name="Authorized area")
    records = {
        "teams": actors["team"],
        "categories": actors["category"],
        "roles": actors["employee"].job_role,
        "areas": area,
        "skills": Skill.objects.create(name="Authorized skill", area=area),
        "tracks": CertTrack.objects.create(name="Authorized track"),
        "workloads": Workload.objects.create(name="Authorized workload"),
        "shifts": ShiftTemplate.objects.create(name="Authorized shift", start=time(8), end=time(16), hours=8),
        "holidays": PublicHoliday.objects.create(
            name="Authorized holiday", date=date(2026, 12, 1), office="Cairo"
        ),
        "targets": KpiTarget.objects.create(
            name="Authorized target",
            kpi="cases_resolved",
            scope="team",
            team=actors["team"],
            target=100,
            amber=90,
            red=80,
            direction="higher_is_better",
        ),
        "ladder": LadderRequirement.objects.create(
            name="Authorized requirement", level="l2", evidence_type="mentoring"
        ),
    }
    client = signed_client(actors["ops"])
    for slug, row in records.items():
        path = f"{prefix}/{slug}/{row.pk}"
        original = row.version
        payload = existing_form_payload(client.get(path, secure=True), original)
        payload["name"] = "Updated " + slug
        response = client.post(path, payload, secure=True)
        assert response.status_code == 302, (slug, response.context and response.context["form"].errors)
        row.refresh_from_db()
        assert row.name == payload["name"] and row.version == original + 1
        create_path = (
            f"{prefix}/{slug}" if slug != "skills" or prefix != "/console" else "/console/config/skills"
        )
        create = client.post(create_path, {**payload, "name": "Created " + slug}, secure=True)
        assert create.status_code == 302, (slug, create.context and create.context["form"].errors)
        created = type(row).objects.get(name="Created " + slug)
        assert created.version == 1 and created.updated_by_id == actors["ops"].pk
        assert SecurityEvent.objects.filter(
            user=actors["ops"], event="record_changed", detail__resource=slug, detail__id=str(created.pk)
        ).exists()
        assert SecurityEvent.objects.filter(
            user=actors["ops"], event="record_changed", detail__resource=slug, detail__id=str(row.pk)
        ).exists()
        response = client.post(path, {**payload, "name": "Stale update"}, secure=True)
        assert response.status_code == 200 and response.context["form"].errors
        row.refresh_from_db()
        assert row.name == payload["name"] and row.version == original + 1


@pytest.mark.parametrize(
    ("role", "prefix"),
    [
        ("manager", "/console"),
        ("manager", "/console/config"),
        ("ops", "/console"),
        ("ops", "/console/config"),
        ("ops", "/console/admin"),
    ],
)
def test_authorized_personal_alias_updates_preserve_scope_and_optimistic_lock(
    actors, signed_client, role, prefix
):
    from datetime import date

    from teamscorecard.org.models import SkillArea
    from teamscorecard.schedule.models import ScheduleDay
    from teamscorecard.scorecards.models import CoachingNote
    from teamscorecard.scorecards.services import snapshot

    person = actors["employee"]
    day = date(2026, 10, 29)
    area = SkillArea.objects.create(name="Authorized depth")
    track = CertTrack.objects.create(name="Authorized personal track")
    records = {
        "engineers": person,
        "quality-scores": QualityScore.objects.create(engineer=person, month=day.replace(day=1)),
        "coaching": CoachingNote.objects.create(
            engineer=person,
            author=actors["manager"],
            date=day,
            title="Before",
            type="coaching",
            summary="Fictional",
        ),
        "certifications": Certification.objects.create(
            engineer=person, exam_code="ALIAS", title="Before", tier="other", track=track
        ),
        "evidence": PromotionEvidence.objects.create(
            engineer=person,
            target_level="l2",
            evidence_type="mentoring",
            cycle="2026-H2",
            description="Fictional",
        ),
        "scorecards": snapshot([person], date(2026, 10, 25))[0],
        "schedule-days": ScheduleDay.objects.create(
            engineer=person, date=day, availability="office", planned_hours=8
        ),
    }
    changes = {
        "engineers": {"career_level": "l2", "depth_area": area.pk},
        "quality-scores": {"csat_pct": "95.5", "csat_responses": "10"},
        "coaching": {"title": "Updated coaching"},
        "certifications": {"title": "Updated certification"},
        "evidence": {"status": "accepted"},
        "scorecards": {"manager_comment": "Independent manager comment"},
        "schedule-days": {"planned_hours": "7.25"},
    }
    client = signed_client(actors[role])
    for slug, row in records.items():
        path = f"{prefix}/{slug}/{row.pk}"
        original = row.version
        saved_version = original + (2 if slug == "evidence" else 1)
        payload = existing_form_payload(
            client.get(path + ("?tab=profile" if slug == "engineers" else ""), secure=True), original
        )
        payload.update(changes[slug])
        if slug == "engineers" and role == "manager":
            forged = {
                **payload,
                "is_active": False,
                "user": actors["other"].pk,
                "team": actors["other_team"].pk,
            }
            assert client.post(path, forged, secure=True).status_code == 403
            row.refresh_from_db()
            assert row.version == original and row.is_active and row.user_id == actors["engineer"].pk
        response = client.post(path, payload, secure=True)
        assert response.status_code == 302, (slug, response.context and response.context["form"].errors)
        row.refresh_from_db()
        assert row.version == saved_version
        if slug == "engineers":
            assert row.is_active and row.user_id == actors["engineer"].pk and row.team_id == actors["team"].pk
        if slug == "coaching":
            assert row.author_id == actors[role].pk
        if slug == "evidence":
            assert row.reviewed_by_id == actors[role].pk and row.reviewed_on is not None
        if slug not in {"engineers", "scorecards"} and not (slug == "evidence" and role == "manager"):
            response = client.post(
                path, {**payload, "version": row.version, "engineer": actors["outsider"].pk}, secure=True
            )
            assert response.status_code == 200 and response.context["form"].errors
            row.refresh_from_db()
            assert row.engineer_id == person.pk and row.version == saved_version
        for name, expected in changes[slug].items():
            actual = getattr(row, name + "_id") if name == "depth_area" else getattr(row, name)
            assert str(actual) == str(expected), (slug, name, actual)
        response = client.post(path, payload, secure=True)
        assert response.status_code == 200 and response.context["form"].errors
        row.refresh_from_db()
        assert row.version == saved_version


@pytest.mark.parametrize("prefix", ["/console", "/console/config", "/console/admin"])
def test_scorecard_alias_recompute_requires_ops_and_fresh_authentication(actors, signed_client, prefix):
    from datetime import date

    from teamscorecard.accounts.models import SecurityEvent
    from teamscorecard.scorecards.services import snapshot

    card = snapshot([actors["employee"]], date(2026, 10, 25))[0]
    path = f"{prefix}/scorecards/{card.pk}"
    payload = {"action": "recompute", "version": card.version}
    for client in (signed_client(actors["manager"]), signed_client(actors["ops"], reauth=False)):
        assert client.post(path, payload, secure=True).status_code == 403
        card.refresh_from_db()
        assert card.version == payload["version"]
        assert not SecurityEvent.objects.filter(
            event="record_changed", detail__resource="scorecards", detail__id=str(card.pk)
        ).exists()
    response = signed_client(actors["ops"]).post(path, payload, secure=True)
    assert response.status_code == 302
    card.refresh_from_db()
    assert card.version == payload["version"] + 1
    assert SecurityEvent.objects.filter(
        user=actors["ops"],
        event="record_changed",
        detail__resource="scorecards",
        detail__id=str(card.pk),
        detail__action="recompute",
    ).exists()


@pytest.mark.parametrize("role", ["engineer", "manager", "ops", "leadership", "plain"])
def test_resource_alias_posts_and_history_enforce_role_scope_and_read_only_boundaries(
    actors, signed_client, role
):
    from datetime import date

    from teamscorecard.notify.models import ReminderLog
    from teamscorecard.org.models import Skill, SkillArea, Workload
    from teamscorecard.schedule.models import ScheduleDay
    from teamscorecard.scorecards.models import CoachingNote
    from teamscorecard.scorecards.services import snapshot
    from teamscorecard.skills.models import SkillRating

    user = actors[role]
    own = getattr(user, "engineer", None) or EngineerFactory(user=user, team=actors["team"])
    same = actors["peer_profile"] if role == "engineer" else actors["employee"]
    day = date(2026, 10, 29)
    track = CertTrack.objects.create(name="Alias fixture")
    area = SkillArea.objects.create(name="Alias fixture")
    skill = Skill.objects.create(name="Alias fixture", area=area)
    workload = Workload.objects.create(name="Alias fixture")
    client = signed_client(user)
    prefixes = ("/console", "/console/config", "/console/admin")
    for scope, person in (("own", own), ("same", same), ("other", actors["outsider"])):
        records = {
            "engineers": person,
            "quality-scores": QualityScore.objects.create(engineer=person, month=day.replace(day=1)),
            "coaching": CoachingNote.objects.create(
                engineer=person, author=actors["manager"], date=day, title="Alias", summary="Fictional"
            ),
            "certifications": Certification.objects.create(
                engineer=person, exam_code="ALIAS", title="Alias", tier="other", track=track
            ),
            "evidence": PromotionEvidence.objects.create(
                engineer=person,
                target_level="l2",
                evidence_type="coaching",
                cycle="2026-H2",
                description="Fictional",
            ),
            "scorecards": snapshot([person], date(2026, 10, 25))[0],
            "reminders": ReminderLog.objects.create(
                engineer=person, date=day, reminder_type="daily", channel="email", result="sent"
            ),
            "skill-ratings": SkillRating.objects.create(engineer=person, skill=skill),
            "schedule-days": ScheduleDay.objects.create(engineer=person, date=day, availability="office"),
        }
        for slug, row in records.items():
            original = row.version
            for prefix in prefixes:
                denied = (
                    role in {"engineer", "plain", "leadership"}
                    or prefix == "/console/admin"
                    and role != "ops"
                    or role == "manager"
                    and scope == "other"
                    or slug in {"reminders", "skill-ratings"}
                    or slug == "engineers"
                    and role == "manager"
                    and scope == "own"
                )
                if not denied:
                    continue
                expected_status = (
                    404 if role == "manager" and scope == "other" and prefix != "/console/admin" else 403
                )
                path = f"{prefix}/{slug}/{row.pk}"
                response = client.post(
                    path,
                    {
                        "version": original,
                        "action": "approve",
                        "validated_level": 4,
                        "status": "accepted",
                    },
                    secure=True,
                )
                assert response.status_code == expected_status, (role, scope, path, response.status_code)
                if (
                    role in {"engineer", "plain"}
                    or role == "manager"
                    and scope == "other"
                    or (prefix == "/console/admin" and role != "ops")
                ):
                    history = client.get(path + "?tab=profile&record_tab=history", secure=True)
                    assert history.status_code == expected_status, (
                        role,
                        scope,
                        path,
                        history.status_code,
                    )
            row.refresh_from_db()
            assert row.version == original, (role, scope, slug)
    if role != "ops":
        for slug, row in (
            ("teams", actors["team"]),
            ("categories", actors["category"]),
            ("roles", own.job_role),
            ("skills", skill),
            ("areas", area),
            ("tracks", track),
            ("workloads", workload),
        ):
            original = row.version
            for prefix in prefixes:
                response = client.post(
                    f"{prefix}/{slug}/{row.pk}", {"version": original, "name": "Unauthorized"}, secure=True
                )
                assert response.status_code == 403, (role, prefix, slug)
            row.refresh_from_db()
            assert row.version == original


# These are expected capabilities, not observed status-code allowlists.
ROUTES = {
    "healthz": ("/healthz", "health"),
    "readyz": ("/readyz", "health"),
    "accounts/invitation/<str:token>": ("/accounts/invitation/not-an-invitation", "public-data"),
    "": ("/", "landing"),
    "my": ("/my", "personal"),
    "my/log": ("/my/log", "personal"),
    "my/log/preview": ("/my/log/preview", "post-only"),
    "my/scorecard": ("/my/scorecard", "personal"),
    "my/leave": ("/my/leave", "personal"),
    "my/leave/preview": ("/my/leave/preview?start_date={date}&end_date={date}", "personal"),
    "my/leave/<uuid:pk>/cancel": ("/my/leave/{leave}/cancel", "post-only"),
    "my/skills": ("/my/skills", "personal"),
    "my/growth": ("/my/growth", "personal"),
    "my/growth/<str:kind>": ("/my/growth/certification", "personal"),
    "my/growth/<str:kind>/<uuid:pk>": ("/my/growth/certification/{cert}", "own-object"),
    "my/settings": ("/my/settings", "personal"),
    "my/settings/export": ("/my/settings/export", "post-only"),
    "my/settings/push": ("/my/settings/push", "post-only"),
    "team/schedule": ("/team/schedule", "public-data"),
    "directory": ("/directory", "public-data"),
    "skills/matrix": ("/skills/matrix", "console"),
    "review": ("/review", "reviewer"),
    "notifications": ("/notifications", "personal"),
    "console": ("/console", "console"),
    "console/logs": ("/console/logs", "console"),
    "console/logs/<uuid:pk>": ("/console/logs/{log}", "console-object"),
    "console/logs/<uuid:pk>/edit": ("/console/logs/{log}/edit", "edit-log"),
    "console/leave/<uuid:pk>": ("/console/leave/{leave}", "console-object"),
    "console/leave": ("/console/leave", "console"),
    "console/calendar/cell": (
        "/console/calendar/cell?engineer={person}&date={date}",
        "schedule-edit",
    ),
    "console/calendar": ("/console/calendar", "public-data"),
    "console/schedule": ("/console/schedule", "console"),
    "console/skills": ("/console/skills", "console"),
    "console/promotion": ("/console/promotion", "reviewer"),
    "console/engineers/<uuid:pk>": ("/console/engineers/{person}", "console-object"),
    "console/config": ("/console/config", "public-data"),
    "console/config/<slug:slug>": ("/console/config/roles", "public-data"),
    "console/config/<slug:slug>/<uuid:pk>": ("/console/config/roles/{job_role}", "public-data"),
    "console/admin/users": ("/console/admin/users", "admin"),
    "console/admin/imports": ("/console/admin/imports", "admin"),
    "console/admin/tokens": ("/console/admin/tokens", "admin"),
    "console/admin/readiness": ("/console/admin/readiness", "admin"),
    "console/admin/audit": ("/console/admin/audit", "admin"),
    "console/admin/channels": ("/console/admin/channels", "admin"),
    "console/admin/jobs/runs": ("/console/admin/jobs/runs", "admin"),
    "console/admin/jobs/runs/<uuid:pk>": ("/console/admin/jobs/runs/{job_run}", "admin"),
    "console/admin/<slug:slug>": ("/console/admin/jobs", "admin"),
    "console/admin/<slug:slug>/<uuid:pk>": ("/console/admin/jobs/{job}", "admin"),
    "console/<slug:slug>": ("/console/quality-scores", "console"),
    "console/<slug:slug>/<uuid:pk>": ("/console/quality-scores/{quality}", "console-object"),
    "analytics": ("/analytics", "analyst"),
    "analytics/engineer/<uuid:pk>": ("/analytics/engineer/{person}", "analytics-object"),
    "analytics/<slug:page>": ("/analytics/time", "analyst"),
    "assistant": ("/assistant", "personal"),
    "manifest.webmanifest": ("/manifest.webmanifest", "public-data"),
    "sw.js": ("/sw.js", "public-data"),
    "offline": ("/offline", "public-data"),
}


def expected(capability, role, scope):
    reviewer = role in {"manager", "ops"}
    analyst = reviewer or role == "leadership"
    visible = role in {"ops", "leadership"} or scope == "own" or role == "manager" and scope == "same"
    if capability == "health":
        return 204
    if capability == "landing":
        return 302
    if capability == "post-only":
        return 405
    if capability in {"personal", "public-data"}:
        return 200
    if capability == "own-object":
        return 200 if scope == "own" else 404
    if capability == "console":
        return 200 if analyst else 403
    if capability == "reviewer":
        return 200 if reviewer else 403
    if capability == "admin":
        return 200 if role == "ops" else 403
    if capability == "analyst":
        return 200 if analyst else 403
    if capability == "analytics-object":
        return 200 if visible else 404
    if capability == "console-object":
        return (200 if visible else 404) if analyst else 403
    if capability == "edit-log":
        if not reviewer:
            return 403
        if not visible:
            return 404
        return 403 if scope == "own" else 200
    if capability == "schedule-edit":
        return (200 if visible else 400) if reviewer else 403
    raise AssertionError(f"Missing expectation for {capability}")


@pytest.mark.parametrize("role", ["engineer", "manager", "ops", "leadership", "plain"])
def test_discovered_application_get_routes_have_exact_role_and_object_scope_outcomes(
    actors, signed_client, role
):
    owned = {
        str(pattern.pattern) for pattern in get_resolver().url_patterns if isinstance(pattern, URLPattern)
    }
    assert owned == set(ROUTES), "Every added application route needs an explicit permission expectation."
    user = actors[role]
    own = getattr(user, "engineer", None) or EngineerFactory(user=user, team=actors["team"])
    same = actors["peer_profile"] if role == "engineer" else actors["employee"]
    today = timezone.now().date()
    AppSetting.objects.update_or_create(
        key="worker_heartbeat", defaults={"value": timezone.now().isoformat()}
    )
    job = JobSetting.objects.get_or_create(job_code="F1")[0]
    job_run = JobRun.objects.create(job_code="F1", team=actors["team"], run_date=today, slot="matrix")
    track = CertTrack.objects.create(name="Matrix fixture")
    client = signed_client(user)
    for scope, person in (("own", own), ("same", same), ("other", actors["outsider"])):
        log = DailyLog.objects.create(engineer=person, log_date=today)
        leave = LeaveRequest.objects.create(engineer=person, start_date=today, end_date=today)
        cert = Certification.objects.create(
            engineer=person, exam_code="MATRIX", title="Scope fixture", tier="other", track=track
        )
        quality = QualityScore.objects.create(engineer=person, month=today.replace(day=1))
        context = {
            "person": person.pk,
            "log": log.pk,
            "leave": leave.pk,
            "cert": cert.pk,
            "quality": quality.pk,
            "job_role": person.job_role_id,
            "job": job.pk,
            "job_run": job_run.pk,
            "date": today,
        }
        for pattern, (template, capability) in ROUTES.items():
            path = template.format(**context)
            response = client.get(path, secure=True)
            assert response.status_code == expected(capability, role, scope), (
                role,
                scope,
                pattern,
                path,
                response.status_code,
            )
        assert client.get("/api/v1/scorecard/" + str(person.pk), secure=True).status_code == 401
    for pattern in ("console/logs/{id}", "console/leave/{id}", "analytics/engineer/{id}"):
        response = client.get("/" + pattern.format(id=uuid4()), secure=True)
        assert response.status_code == (
            403 if role in {"engineer", "plain"} and not pattern.startswith("analytics") else 404
        )


@pytest.mark.parametrize("role", ["manager", "ops"])
def test_self_review_posts_are_forbidden_before_form_validation(actors, signed_client, role):
    user = actors[role]
    person = getattr(user, "engineer", None) or EngineerFactory(user=user, team=actors["team"])
    today = timezone.now().date()
    log = DailyLog.objects.create(engineer=person, log_date=today, status="submitted")
    leave = LeaveRequest.objects.create(engineer=person, start_date=today, end_date=today)
    client = signed_client(user)
    for path in (f"/console/logs/{log.pk}", f"/console/leave/{leave.pk}"):
        assert client.post(path, {}, secure=True).status_code == 403
    log.refresh_from_db()
    leave.refresh_from_db()
    assert log.status == "submitted" and leave.status == "requested"


def test_manager_career_edit_is_narrow_versioned_scoped_and_not_self_service(actors, signed_client):
    client = signed_client(actors["manager"])
    person = actors["employee"]
    url = f"/console/engineers/{person.pk}?tab=profile"
    response = client.get(url, secure=True)
    assert response.status_code == 200
    assert set(response.context["form"].fields) == {"career_level", "depth_area"}
    values = {"version": person.version, "career_level": "l2", "depth_area": ""}
    assert client.post(url, {**values, "team": actors["other_team"].pk}, secure=True).status_code == 403
    assert client.post(url, values, secure=True).status_code == 302
    person.refresh_from_db()
    assert person.career_level == "l2" and person.team_id == actors["team"].pk
    assert client.post(url, values, secure=True).status_code == 200
    person.refresh_from_db()
    assert person.version == values["version"] + 1
    assert (
        client.post(f"/console/engineers/{actors['manager_profile'].pk}", values, secure=True).status_code
        == 403
    )
    assert client.post(f"/console/engineers/{actors['outsider'].pk}", values, secure=True).status_code == 404
    assert client.get("/console/certifications?new=1", secure=True).status_code == 403
    assert client.get("/console/admin/engineers", secure=True).status_code == 403


def test_manager_evidence_decision_cannot_rewrite_submitted_evidence(actors, signed_client):
    row = PromotionEvidence.objects.create(
        engineer=actors["employee"],
        target_level="l2",
        evidence_type="mentoring",
        status="submitted",
        cycle="2026-H2",
        description="Independent fixture",
    )
    client = signed_client(actors["manager"])
    url = f"/console/evidence/{row.pk}"
    response = client.get(url, secure=True)
    assert response.status_code == 200 and set(response.context["form"].fields) == {"status"}
    data = {"status": "accepted", "version": row.version}
    assert client.post(url, {**data, "description": "Rewritten"}, secure=True).status_code == 403
    assert client.post(url, data, secure=True).status_code == 302
    row.refresh_from_db()
    assert row.description == "Independent fixture" and row.status == "accepted"
    assert row.reviewed_by_id == actors["manager"].pk
    day = timezone.now().date()
    assert (
        signed_client(actors["leadership"])
        .post("/skills/matrix", {"engineer": row.engineer_id, "date": day}, secure=True)
        .status_code
        == 403
    )
