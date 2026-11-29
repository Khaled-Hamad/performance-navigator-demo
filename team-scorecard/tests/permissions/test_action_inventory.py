import json

import pytest
from django.db import transaction
from django.test import Client

from teamscorecard.console.resources import RESOURCES
from teamscorecard.daylog.models import TimeEntry
from teamscorecard.jobs.models import JobRun
from teamscorecard.notify.models import Notification, PushSubscription
from teamscorecard.schedule.models import ScheduleDay
from tests.http import response_body
from tests.permissions.test_discovered_surfaces import ROLES, scope_people
from tests.permissions.test_discovered_surfaces import inventory as inventory
from tests.permissions.test_discovered_surfaces import surfaces as surfaces
from tests.permissions.test_url_matrix import existing_form_payload

pytestmark = pytest.mark.django_db


def actor_client(actors, signed_client, role):
    return Client() if role == "anonymous" else signed_client(actors[role])


def post_control(
    client,
    path,
    payload,
    status,
    rows,
    role,
    scope,
    control,
    record=None,
    changed=False,
    expected_fields=None,
    effects=None,
):
    original = record.version if record is not None else None
    with transaction.atomic():
        response = client.post(path, payload, secure=True)
        assert response.status_code == status, (role, scope, control, path, status, response.status_code)
        assert response["X-Content-Type-Options"] == "nosniff"
        if record is not None:
            record.refresh_from_db()
            assert (record.version != original) == changed
            for name, value in (expected_fields or {}).items():
                assert getattr(record, name) == value
        if effects is not None:
            effects(response)
        rows.append(
            {
                "path": path,
                "method": "POST",
                "role": role,
                "scope": scope,
                "control": control,
                "expected": status,
                "actual": response.status_code,
                "changed": changed,
                "effects_checked": effects is not None,
            }
        )
        transaction.set_rollback(True)
    if record is not None:
        record.refresh_from_db()
    return response


def independent_reviewer_status(role, scope):
    if role == "anonymous":
        return 302
    if role not in {"manager", "ops"} or scope == "own":
        return 403
    if role == "manager" and scope == "other":
        return 404
    return None


def day_payload(actors, log, intent, stale=False):
    from teamscorecard.daylog.services import COUNTERS

    return {
        **dict.fromkeys(COUNTERS, 1),
        "date": log.log_date,
        "version": log.version + int(stale),
        "intent": intent,
        "engineer": actors["outsider"].pk,
        "status": "approved",
        "reviewed_by": actors["ops"].pk,
        "entries-TOTAL_FORMS": "1",
        "entries-INITIAL_FORMS": "0",
        "entries-0-category": actors["category"].pk,
        "entries-0-hours": "8",
        "entries-0-case_number": "CASE-123456",
    }


@pytest.mark.parametrize("role", ROLES)
def test_log_edit_preview_and_personal_save_every_state_and_scope(
    actors, surfaces, signed_client, role, inventory
):
    client = actor_client(actors, signed_client, role)
    for scope, person, _ in scope_people(actors, role):
        log = surfaces["records"][person.pk]["logs"]
        denied = independent_reviewer_status(role, scope)
        for state in ("draft", "submitted", "returned", "approved"):
            log.status = state
            log.save()
            for stale in (False, True):
                for intent in ("draft", "submit"):
                    payload = day_payload(actors, log, intent, stale)
                    changed = denied is None and state != "approved" and not stale
                    post_control(
                        client,
                        f"/console/logs/{log.pk}/edit",
                        payload,
                        denied or (403 if state == "approved" else 409 if stale else 302),
                        inventory,
                        role,
                        scope,
                        f"log-edit:{state}:{intent}:stale={stale}",
                        log,
                        changed,
                        {
                            "engineer_id": person.pk,
                            "status": "submitted"
                            if intent == "submit"
                            else "returned"
                            if state in {"returned", "submitted"}
                            else "draft",
                        }
                        if changed
                        else None,
                    )
            visible = (
                role in {"ops", "leadership"}
                or role == "manager"
                and scope != "other"
                or role == "engineer"
                and scope == "own"
            )
            preview_status = (
                302
                if role == "anonymous"
                else 404
                if not visible
                else 403
                if role == "leadership" and scope != "own" or state == "approved"
                else 200
            )
            post_control(
                client,
                "/my/log/preview",
                {**day_payload(actors, log, "draft"), "preview_engineer": person.pk},
                preview_status,
                inventory,
                role,
                scope,
                f"log-preview:{state}:never-mutates",
                log,
            )
        if role in {"plain", "anonymous"}:
            post_control(
                client,
                "/my/log",
                day_payload(actors, log, "submit"),
                302 if role == "anonymous" else 404,
                inventory,
                role,
                scope,
                "personal-log:missing-profile",
                log,
            )
            continue
        own = surfaces["records"][actors[role].engineer.pk]["logs"]
        own.status = "draft"
        own.save()

        def own_only(_, person=person, own=own):
            foreign = surfaces["records"][actors["outsider"].pk]["logs"]
            foreign.refresh_from_db()
            assert foreign.engineer_id == actors["outsider"].pk
            assert foreign.reviewed_by_id is None
            own.refresh_from_db()
            assert own.engineer_id == actors[role].engineer.pk
            assert own.reviewed_by_id is None and own.status == "submitted"

        post_control(
            client,
            "/my/log",
            {**day_payload(actors, own, "submit"), "engineer": person.pk},
            302,
            inventory,
            role,
            scope,
            "personal-log:crafted-owner-status-reviewer-ignored",
            own,
            True,
            effects=own_only,
        )


@pytest.mark.parametrize("role", ROLES)
def test_each_log_and_leave_action_in_every_status_role_and_scope(
    actors, surfaces, signed_client, role, inventory
):
    client = actor_client(actors, signed_client, role)
    for scope, person, _ in scope_people(actors, role):
        rows = surfaces["records"][person.pk]
        log = rows["logs"]
        TimeEntry.objects.create(
            daily_log=log,
            engineer=person,
            entry_date=log.log_date,
            category=actors["category"],
            hours=8,
            case_number="CASE-123456",
        )
        denied = independent_reviewer_status(role, scope)
        for state in ("draft", "submitted", "returned", "approved"):
            log.status = state
            log.save()
            for action in ("approve", "return", "reopen"):
                valid = (
                    state == "submitted"
                    and action in {"approve", "return"}
                    or state == "approved"
                    and action == "reopen"
                )
                status = denied or (302 if valid else 200)
                payload = {
                    "version": log.version,
                    "action": action,
                    "comment": "Fictional independent review",
                }
                post_control(
                    client,
                    f"/console/logs/{log.pk}",
                    payload,
                    status,
                    inventory,
                    role,
                    scope,
                    f"log:{state}:{action}",
                    log,
                    changed=denied is None and valid,
                )
                post_control(
                    client,
                    f"/console/logs/{log.pk}",
                    {**payload, "version": log.version + 10},
                    denied or 200,
                    inventory,
                    role,
                    scope,
                    f"log:{state}:{action}:stale",
                    log,
                )
        leave = rows["leave"]
        schedule = rows["schedule-days"]
        schedule.availability, schedule.planned_hours = "office", 8
        schedule.save()
        for state in ("requested", "approved", "rejected", "cancelled"):
            leave.status = state
            leave.save()
            for action in ("approve", "reject", "cancel"):
                valid = (
                    state == "requested"
                    and action in {"approve", "reject"}
                    or state == "approved"
                    and action == "cancel"
                )
                payload = {
                    "version": leave.version,
                    "action": action,
                    "comment": "Fictional independent decision",
                }
                post_control(
                    client,
                    f"/console/leave/{leave.pk}",
                    payload,
                    denied or (302 if valid else 200),
                    inventory,
                    role,
                    scope,
                    f"leave:{state}:{action}",
                    leave,
                    changed=denied is None and valid,
                )
                post_control(
                    client,
                    f"/console/leave/{leave.pk}",
                    {**payload, "version": leave.version + 10},
                    denied or 200,
                    inventory,
                    role,
                    scope,
                    f"leave:{state}:{action}:stale",
                    leave,
                )


@pytest.mark.parametrize("role", ROLES)
def test_all_evidence_alias_decisions_and_skill_validation_aliases(
    actors, surfaces, signed_client, role, inventory
):
    client = actor_client(actors, signed_client, role)
    for scope, person, _ in scope_people(actors, role):
        rows = surfaces["records"][person.pk]
        denied = independent_reviewer_status(role, scope)
        for prefix in ("/console", "/console/config", "/console/admin"):
            row = rows["evidence"]
            path = f"{prefix}/evidence/{row.pk}"
            boundary = (
                302
                if role == "anonymous"
                else 403
                if prefix == "/console/admin" and role != "ops"
                else denied
            )
            for action in ("accepted", "not_accepted"):
                if boundary is None or (
                    scope == "own"
                    and role in {"manager", "ops"}
                    and (prefix != "/console/admin" or role == "ops")
                ):
                    payload = existing_form_payload(client.get(path, secure=True), row.version)
                else:
                    payload = {"version": row.version}
                payload["status"] = action
                post_control(
                    client,
                    path,
                    payload,
                    boundary or 302,
                    inventory,
                    role,
                    scope,
                    "evidence-alias:" + action,
                    row,
                    changed=boundary is None,
                )
        rating = rows["skill-ratings"]
        for prefix in ("/skills/matrix", "/console/skills"):
            payload = {"id": rating.pk, "version": rating.version, "validated_level": 4, "target_level": 4}
            post_control(
                client,
                prefix,
                payload,
                denied or 302,
                inventory,
                role,
                scope,
                "skill-validate",
                rating,
                changed=denied is None,
            )
            post_control(
                client,
                prefix,
                {**payload, "version": rating.version + 10},
                denied or 409,
                inventory,
                role,
                scope,
                "skill-validate:stale",
                rating,
            )
        for action in ("accept", "not_accepted"):
            evidence = rows["evidence"]
            payload = {"evidence": evidence.pk, "version": evidence.version, "action": action}
            status = 400 if role == "manager" and scope == "other" else denied or 302
            post_control(
                client,
                "/console/promotion",
                payload,
                status,
                inventory,
                role,
                scope,
                "promotion:" + action,
                evidence,
                changed=denied is None,
            )


@pytest.mark.parametrize("role", ROLES)
def test_crafted_personal_post_cannot_write_someone_else_or_review_own_data(
    actors, surfaces, signed_client, role, inventory
):
    client = actor_client(actors, signed_client, role)
    for scope, person, _ in scope_people(actors, role):
        rows = surfaces["records"][person.pk]
        own = role not in {"plain", "anonymous"} and scope == "own"
        status = 302 if role == "anonymous" else 302 if own else 404
        rating = rows["skill-ratings"]
        post_control(
            client,
            "/my/skills",
            {
                "id": rating.pk,
                "version": rating.version,
                "self_level": 4,
                "validated_level": 4,
                "validated_by": actors["ops"].pk,
                "engineer": person.pk,
            },
            status,
            inventory,
            role,
            scope,
            "forged-self-assessment",
            rating,
            changed=own,
            expected_fields={"validated_level": None, "validated_by_id": None, "self_level": 4}
            if own
            else None,
        )
        rating.refresh_from_db()
        assert rating.validated_level is None and rating.validated_by_id is None
        leave = rows["leave"]
        post_control(
            client,
            f"/my/leave/{leave.pk}/cancel",
            {"version": leave.version, "action": "cancel", "engineer": person.pk},
            status,
            inventory,
            role,
            scope,
            "own-request-cancellation",
            leave,
            changed=own,
        )
        evidence = rows["evidence"]
        path = f"/my/growth/evidence/{evidence.pk}"
        if own:
            response = client.get(path, secure=True)
            form = response.context["form"]
            payload = {name: value for name, value in form.initial.items() if value is not None}
            payload.update(version_token=evidence.version, status="accepted", reviewed_by=actors["ops"].pk)
        else:
            payload = {"version_token": evidence.version, "status": "accepted", "engineer": person.pk}
        response = post_control(
            client,
            path,
            payload,
            status,
            inventory,
            role,
            scope,
            "forged-self-evidence",
            evidence,
            changed=own,
            expected_fields={"status": "submitted", "reviewed_by_id": None} if own else None,
        )
        if own:
            assert response.status_code == 302
        evidence.refresh_from_db()
        assert evidence.status == "planned" and evidence.reviewed_by_id is None


@pytest.mark.parametrize("role", ROLES)
def test_sensitive_actions_reject_wrong_roles_and_stale_reauthentication(
    actors, surfaces, signed_client, role, inventory
):
    client = Client() if role == "anonymous" else signed_client(actors[role], reauth=False)
    expected = 302 if role == "anonymous" else 403
    controls = {
        "/console/admin/users": [
            {"action": action, "target": actors["engineer"].pk, "roles": ["ops_admin"]}
            for action in (
                "roles",
                "deactivate",
                "activate",
                "reset_mfa",
                "revoke_sessions",
                "invite",
                "resend",
                "revoke_invitation",
            )
        ],
        "/console/admin/tokens": [{"revoke": "invalid"}, {"name": "Forbidden token"}],
        "/console/admin/readiness": [{"key": "BACKFILL_DAYS"}],
        "/console/admin/channels": [
            {"action": "send"},
            {"action": "confirm", "notification": "invalid", "received": True},
        ],
        "/console/admin/jobs/runs": [{"code": "F1", "team": actors["team"].pk, "date": surfaces["today"]}],
        "/console/admin/imports": [{"confirm": "invalid"}],
    }
    for path, payloads in controls.items():
        for payload in payloads:
            post_control(
                client,
                path,
                payload,
                expected,
                inventory,
                role,
                "own",
                "fresh-reauthentication-required:" + str(payload.get("action", "submit")),
            )


def test_malformed_record_references_are_scoped_not_server_errors(actors, surfaces, signed_client, inventory):
    client = signed_client(actors["ops"])
    for path, payload in (
        ("/notifications", {"id": "invalid"}),
        ("/my/scorecard", {"snapshot": "invalid"}),
        ("/console/admin/users", {"action": "roles", "target": "invalid"}),
        ("/console/admin/users", {"action": "resend", "target": "invalid"}),
        ("/console/admin/tokens", {"revoke": "invalid"}),
        ("/console/admin/imports", {"confirm": "invalid"}),
    ):
        post_control(client, path, payload, 404, inventory, "ops", "own", "malformed-UUID")
    post_control(
        signed_client(actors["plain"]),
        "/assistant",
        {"message": "my week"},
        404,
        inventory,
        "plain",
        "own",
        "unlinked-assistant",
    )


def test_subject_access_json_streams_complete_own_data_and_only_shared_coaching(
    actors, surfaces, signed_client, inventory
):
    client = signed_client(actors["engineer"])
    own = surfaces["records"][actors["employee"].pk]
    note = own["coaching"]
    response = client.post("/my/settings/export", secure=True)
    assert response.status_code == 200 and response.streaming
    payload = json.loads(response_body(response))
    assert set(payload) == {
        "dailylog",
        "timeentry",
        "scheduleday",
        "leaverequest",
        "skillrating",
        "weeklyscorecard",
        "qualityscore",
        "certification",
        "promotionevidence",
        "shared_coaching",
    }
    assert payload["shared_coaching"] == []
    assert all(
        row["engineer_id"] == str(actors["employee"].pk)
        for name, rows in payload.items()
        for row in rows
        if name != "shared_coaching"
    )
    note.shared_with_engineer = True
    note.save()
    response = client.post("/my/settings/export", secure=True)
    shared = json.loads(response_body(response))["shared_coaching"]
    assert len(shared) == 1 and shared[0]["summary"] == "Unshared fixture coaching"
    inventory.append(
        {
            "path": "/my/settings/export",
            "method": "POST",
            "role": "engineer",
            "scope": "own",
            "control": "lazy JSON; complete object families; private/shared coaching; no other owners",
            "expected": 200,
            "actual": response.status_code,
        }
    )


@pytest.mark.parametrize("role", ROLES)
def test_denied_writes_cover_every_resource_slug_and_alias(actors, surfaces, signed_client, role, inventory):
    client = actor_client(actors, signed_client, role)
    for scope, person, _ in scope_people(actors, role):
        for slug, spec in RESOURCES.items():
            row = surfaces["records"][person.pk][slug]
            for prefix in ("/console", "/console/config", "/console/admin"):
                denial = (
                    302
                    if role == "anonymous"
                    else 403
                    if prefix == "/console/admin" and role != "ops"
                    else 403
                    if spec.reference and role != "ops"
                    else 403
                    if not spec.reference and role in {"engineer", "plain", "leadership"}
                    else 404
                    if not spec.reference and role == "manager" and scope == "other"
                    else 403
                    if spec.read_only
                    else 403
                    if slug == "engineers" and role == "manager" and scope == "own"
                    else None
                )
                if denial is None:
                    continue
                for path in (f"{prefix}/{slug}", f"{prefix}/{slug}/{row.pk}"):
                    if denial == 404 and not path.endswith(str(row.pk)):
                        continue
                    if path == "/console/skills" and role in {"manager", "ops"}:
                        continue
                    post_control(
                        client,
                        path,
                        {
                            "version": row.version,
                            "engineer": person.pk,
                            "name": "Forbidden edit",
                            "status": "accepted",
                            "validated_level": 4,
                        },
                        denial,
                        inventory,
                        role,
                        scope,
                        "all-resource-write-boundaries",
                        row,
                    )


@pytest.mark.parametrize("role", ROLES)
def test_all_bulk_actions_status_stale_self_and_team_boundaries(
    actors, surfaces, signed_client, role, inventory
):
    client = actor_client(actors, signed_client, role)
    for scope, person, _ in scope_people(actors, role):
        log = surfaces["records"][person.pk]["logs"]
        ScheduleDay.objects.filter(engineer=person).update(
            availability="office", planned_hours=8, is_working=True
        )
        log.total_hours = log.productive_hours = 8
        log.cases_resolved, log.fcr_cases = 2, 1
        TimeEntry.objects.create(
            daily_log=log,
            engineer=person,
            entry_date=log.log_date,
            category=actors["category"],
            hours=8,
            case_number="CASE-123456",
        )
        denied = independent_reviewer_status(role, scope)
        for state in ("draft", "submitted", "returned", "approved"):
            log.status = state
            log.save()
            for action in ("approve_clean", "approve_selected", "return"):
                for stale in (False, True):
                    changed = denied is None and state == "submitted" and not stale
                    post_control(
                        client,
                        "/review",
                        {
                            "action": action,
                            "comment": "Fictional review",
                            "selected": [f"{log.pk}:{log.version + int(stale)}"],
                        },
                        denied or 302,
                        inventory,
                        role,
                        scope,
                        f"bulk:{action}:{state}:stale={stale}",
                        log,
                        changed,
                        {"status": "returned" if action == "return" else "approved"} if changed else None,
                    )


@pytest.mark.parametrize("role", ROLES)
def test_planner_actions_and_every_cell_and_skill_editor_origin(
    actors, surfaces, signed_client, role, inventory
):
    from urllib.parse import urlencode, urlsplit

    client = actor_client(actors, signed_client, role)
    for scope, person, _ in scope_people(actors, role):
        rows = surfaces["records"][person.pk]
        boundary = (
            302
            if role == "anonymous"
            else 403
            if role not in {"manager", "ops"}
            else 400
            if role == "manager" and scope == "other"
            else None
        )
        for action in ("fill", "publish"):
            before = ScheduleDay.objects.filter(engineer__team=person.team).count()

            def planned(response, boundary=boundary, action=action, person=person, before=before):
                if boundary is None:
                    assert urlsplit(response.url).path == "/console/schedule"
                    if action == "publish":
                        assert JobRun.objects.filter(job_code="F8", team=person.team).count() == 1
                    else:
                        assert ScheduleDay.objects.filter(engineer__team=person.team).count() > before
                else:
                    assert ScheduleDay.objects.filter(engineer__team=person.team).count() == before
                    assert not JobRun.objects.filter(job_code="F8", team=person.team).exists()

            post_control(
                client,
                "/console/schedule",
                {"action": action, "team": person.team_id, "date": surfaces["today"]},
                (200 if boundary == 400 else boundary) or 302,
                inventory,
                role,
                scope,
                "planner:" + action,
                changed=boundary is None,
                effects=planned,
            )
        cell = rows["schedule-days"]
        for origin in ("calendar", "planner"):
            path = "/console/calendar/cell?" + urlencode(
                {
                    "origin": origin,
                    "engineer": person.pk,
                    "date": cell.date,
                    "team": person.team_id,
                    "anchor": cell.date,
                    "view": "week",
                }
            )
            for stale in (False, True):
                response = post_control(
                    client,
                    path,
                    {
                        "version_token": cell.version + int(stale),
                        "availability": "remote",
                        "planned_hours": "6",
                        "notes": "Fixture handover",
                        "confirm_leave_override": "on",
                    },
                    boundary or (200 if stale else 302),
                    inventory,
                    role,
                    scope,
                    f"schedule-origin:{origin}:stale={stale}",
                    cell,
                    boundary is None and not stale,
                    {"availability": "remote", "planned_hours": 6}
                    if boundary is None and not stale
                    else None,
                )
                if boundary is None and not stale:
                    assert urlsplit(response.url).path == (
                        "/console/calendar" if origin == "calendar" else "/console/schedule"
                    )
        rating = rows["skill-ratings"]
        for alias in ("/skills/matrix", "/console/skills"):
            for origin in ("matrix", "engineer360"):
                for stale in (False, True):
                    denied = boundary or (403 if scope == "own" else None)
                    response = post_control(
                        client,
                        alias + "?" + urlencode({"origin": origin, "engineer": person.pk}),
                        {
                            "id": rating.pk,
                            "version": rating.version + int(stale),
                            "validated_level": 2,
                            "target_level": 3,
                            "evidence": "Fixture",
                        },
                        denied or (409 if stale else 302),
                        inventory,
                        role,
                        scope,
                        f"skill-origin:{origin}:stale={stale}",
                        rating,
                        denied is None and not stale,
                        {"validated_level": 2} if denied is None and not stale else None,
                    )
                    if denied is None and not stale:
                        assert urlsplit(response.url).path == (
                            f"/console/engineers/{person.pk}" if origin == "engineer360" else alias
                        )


@pytest.mark.parametrize("role", ROLES)
def test_account_owned_actions_ignore_crafted_other_account_and_snapshot_ids(
    actors, surfaces, signed_client, role, inventory
):
    client = actor_client(actors, signed_client, role)
    own_user = actors["engineer"] if role == "anonymous" else actors[role]
    own_push = PushSubscription.objects.create(
        user=own_user,
        endpoint=f"https://updates.push.services.mozilla.com/wpush/v2/{own_user.pk}",
        p256dh="A" * 32,
        auth="B" * 32,
    )
    foreign_push = PushSubscription.objects.create(
        user=actors["other"],
        endpoint="https://updates.push.services.mozilla.com/wpush/v2/other",
        p256dh="C" * 32,
        auth="D" * 32,
    )

    def subscriptions(_):
        assert PushSubscription.objects.filter(pk=own_push.pk).exists() == (role == "anonymous")
        assert PushSubscription.objects.filter(pk=foreign_push.pk).exists()

    post_control(
        client,
        "/my/settings",
        {"action": "delete_push", "user": actors["other"].pk},
        302,
        inventory,
        role,
        "own",
        "delete only authenticated account subscriptions",
        changed=role != "anonymous",
        effects=subscriptions,
    )
    original = own_user.security_version

    def sessions(_):
        own_user.refresh_from_db()
        assert own_user.security_version == original + int(role != "anonymous")

    post_control(
        client,
        "/my/settings",
        {"action": "signout_all", "user": actors["other"].pk},
        302,
        inventory,
        role,
        "own",
        "revoke only authenticated account sessions",
        changed=role != "anonymous",
        effects=sessions,
    )
    own_user.refresh_from_db()
    client = actor_client(actors, signed_client, role)
    for scope, person, _ in scope_people(actors, role):
        user = own_user if scope == "own" else person.user
        notice = Notification.objects.create(user=user, kind="fixture", title="Fixture", body="Fixture")

        def read(_, notice=notice, scope=scope):
            notice.refresh_from_db()
            assert (notice.read_at is not None) == (role != "anonymous" and scope == "own")

        post_control(
            client,
            "/notifications",
            {"id": notice.pk, "user": user.pk},
            302 if role == "anonymous" or scope == "own" else 404,
            inventory,
            role,
            scope,
            "notification ownership",
            effects=read,
            changed=role != "anonymous" and scope == "own",
        )
        snapshot = surfaces["records"][person.pk]["scorecards"]
        post_control(
            client,
            "/my/scorecard",
            {"snapshot": snapshot.pk, "engineer": person.pk},
            302 if role == "anonymous" or scope == "own" and role != "plain" else 404,
            inventory,
            role,
            scope,
            "snapshot acknowledgment ownership",
            snapshot,
            expected_fields={"acknowledged": role not in {"plain", "anonymous"} and scope == "own"},
        )
    response = post_control(
        client,
        "/my/growth",
        {"action": "talk", "engineer": actors["outsider"].pk},
        302 if role == "anonymous" else 404 if role == "plain" else 200,
        inventory,
        role,
        "own",
        "career talk uses authenticated engineer only",
    )
    if role not in {"plain", "anonymous"}:
        assert response["Content-Type"].startswith("text/calendar")
        assert str(own_user.engineer.pk).encode() in response_body(response)
        assert str(actors["outsider"].pk).encode() not in response_body(response)


@pytest.mark.parametrize("role", ROLES)
def test_private_leave_and_coaching_projections_across_every_record_alias(
    actors, surfaces, signed_client, role, inventory
):
    client = actor_client(actors, signed_client, role)
    for scope, person, _ in scope_people(actors, role):
        private = (
            role == "ops"
            or role == "manager"
            and scope != "other"
            or (role not in {"plain", "anonymous"} and scope == "own")
        )
        for slug in ("leave", "schedule-days", "coaching"):
            row = surfaces["records"][person.pk][slug]
            for prefix in (
                ("/console",) if slug == "leave" else ("/console", "/console/config", "/console/admin")
            ):
                status = (
                    302
                    if role == "anonymous"
                    else 403
                    if role in {"engineer", "plain"} or prefix == "/console/admin" and role != "ops"
                    else 403
                    if slug == "coaching" and role == "leadership"
                    else 404
                    if role == "manager" and scope == "other"
                    else 200
                )
                for history in (False, True):
                    path = f"{prefix}/{slug}/{row.pk}" + ("?record_tab=history" if history else "")
                    response = client.get(path, secure=True)
                    assert response.status_code == status, (role, scope, path, response_body(response))
                    if status == 200:
                        body = response_body(response)
                        if not private:
                            assert b"Private fixture reason" not in body
                            assert b"sick_leave" not in body
                            assert b"Sick leave" not in body
                        if slug != "coaching":
                            assert b"Unshared fixture coaching" not in body
                    inventory.append(
                        {
                            "path": path,
                            "method": "GET",
                            "role": role,
                            "scope": scope,
                            "control": "private leave/coaching projections and trigger history",
                            "expected": status,
                            "actual": response.status_code,
                            "private_identity_access": private,
                        }
                    )
