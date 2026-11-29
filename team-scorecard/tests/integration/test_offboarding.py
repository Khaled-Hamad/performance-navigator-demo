import csv
import io

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.forms.models import model_to_dict

from teamscorecard.accounts.models import SecurityEvent
from teamscorecard.accounts.services import (
    accept_invitation,
    issue_invitation,
    locked_account,
    offboard_engineer,
    validate_account_change,
)
from teamscorecard.console.resources import RESOURCES
from teamscorecard.org.models import Engineer
from teamscorecard.setup.imports import COLUMNS, apply, preview
from tests.http import response_body

pytestmark = pytest.mark.django_db


def profile_payload(engineer, **changes):
    values = model_to_dict(engineer, fields=RESOURCES["engineers"].fields)
    values = {key: "" if value is None else value for key, value in values.items()}
    return {**values, "version": engineer.version, **changes}


def test_failed_multirow_engineer_import_rolls_back_account_deactivation_and_profile_changes(actors):
    person, manager, ops = actors["employee"], actors["manager_profile"], actors["ops"]
    manager.user.groups.add(Group.objects.get(name="ops_admin"))
    stream = io.StringIO()
    writer = csv.DictWriter(stream, COLUMNS["engineers"])
    writer.writeheader()
    for profile in (person, manager):
        writer.writerow(
            {
                "full_name": profile.full_name,
                "email": profile.email,
                "team": profile.team.name,
                "job_role": profile.job_role.name,
                "work_mode": profile.work_mode,
                "start_date": "2025-01-01",
                "left_on": "2026-10-29",
            }
        )
    batch = preview(ops, "engineers", stream.getvalue(), "atomic-offboarding.csv")
    assert batch.rows_ok == 2 and not batch.rows_failed
    before = person.user.security_version
    with pytest.raises(ValidationError, match="two active Ops"):
        apply(ops, batch.pk)
    person.refresh_from_db()
    person.user.refresh_from_db()
    batch.refresh_from_db()
    assert person.left_on is None and person.user.is_active and person.user.security_version == before
    assert batch.state == "preview" and len(batch.payload) == 2
    assert not SecurityEvent.objects.filter(event="account_deactivate").exists()


@pytest.mark.parametrize("changes", ({"left_on": "2026-10-29"}, {"left_on": "2099-12-31"}, {"is_active": ""}))
def test_profile_offboarding_is_atomic_revokes_sessions_and_does_not_auto_restore(
    actors, signed_client, changes
):
    person = actors["employee"]
    own = signed_client(person.user)
    admin = signed_client(actors["ops"])
    version = person.user.security_version
    response = admin.post(
        f"/console/engineers/{person.pk}",
        profile_payload(person, **changes),
        secure=True,
    )
    assert response.status_code == 302
    person.refresh_from_db()
    person.user.refresh_from_db()
    assert not person.user.is_active and person.user.security_version == version + 1
    assert own.get("/my", secure=True).status_code == 302
    assert SecurityEvent.objects.filter(
        event="account_deactivate", detail__reason="engineer_offboarding"
    ).exists()
    assert (
        admin.post(
            "/console/admin/users", {"action": "activate", "target": person.user_id}, secure=True
        ).status_code
        == 400
    )
    response = admin.post(
        f"/console/engineers/{person.pk}",
        profile_payload(person, left_on="", is_active=True),
        secure=True,
    )
    assert response.status_code == 302
    person.user.refresh_from_db()
    assert not person.user.is_active
    assert (
        admin.post(
            "/console/admin/users", {"action": "activate", "target": person.user_id}, secure=True
        ).status_code
        == 302
    )
    person.user.refresh_from_db()
    assert person.user.is_active


def test_csv_offboarding_happens_on_apply_not_preview_and_preserves_admin_guards(actors, signed_client):
    person, ops = actors["employee"], actors["ops"]
    row = {
        "full_name": person.full_name,
        "email": person.email,
        "team": person.team.name,
        "job_role": person.job_role.name,
        "work_mode": person.work_mode,
        "career_level": person.career_level,
        "start_date": "2025-01-01",
        "left_on": "2026-10-29",
    }
    stream = io.StringIO()
    writer = csv.DictWriter(stream, COLUMNS["engineers"])
    writer.writeheader()
    writer.writerow(row)
    batch = preview(ops, "engineers", stream.getvalue(), "offboarding.csv")
    assert not batch.errors
    person.user.refresh_from_db()
    assert person.user.is_active
    apply(ops, batch.pk)
    person.user.refresh_from_db()
    assert not person.user.is_active
    person.refresh_from_db()
    assert person.left_on.isoformat() == "2026-10-29"

    manager = actors["manager_profile"]
    ops_group = Group.objects.get(name="ops_admin")
    manager.user.groups.add(ops_group)
    with locked_account(manager.user_id) as target:
        with pytest.raises(ValidationError, match="two active Ops"):
            validate_account_change(ops, target, "deactivate")
        with pytest.raises(ValidationError, match="two active Ops"):
            validate_account_change(ops, target, "roles", ["engineer"])
        with pytest.raises(ValidationError, match="valid role"):
            validate_account_change(ops, target, "roles", ["unknown"])
    response = signed_client(ops).post(
        f"/console/engineers/{manager.pk}", profile_payload(manager, left_on="2026-10-29"), secure=True
    )
    assert response.status_code == 200 and b"two active Ops" in response_body(response)
    manager.refresh_from_db()
    manager.user.refresh_from_db()
    assert manager.left_on is None and manager.user.is_active
    actors["plain"].groups.add(ops_group)
    with locked_account(manager.user_id) as target:
        validate_account_change(ops, target, "roles", ["engineer"])
        validate_account_change(ops, target, "deactivate")


def test_offboarding_refuses_self_account_unlink_and_requires_reauthentication(actors, signed_client):
    person, ops = actors["employee"], actors["ops"]
    client = signed_client(ops)
    response = client.post(
        f"/console/engineers/{person.pk}",
        profile_payload(person, user="", left_on="2026-10-29"),
        secure=True,
    )
    assert response.status_code == 200 and b"linked account cannot be changed" in response_body(response)
    person.refresh_from_db()
    assert person.user_id and person.left_on is None
    response = signed_client(ops, reauth=False).post(
        f"/console/engineers/{person.pk}", profile_payload(person, left_on="2026-10-29"), secure=True
    )
    assert response.status_code == 403
    person.refresh_from_db()
    person.user.refresh_from_db()
    assert person.left_on is None and person.user.is_active
    person.left_on = person.start_date
    with pytest.raises(PermissionDenied):
        offboard_engineer(person.user, person)
    person.user.groups.add(Group.objects.get(name="ops_admin"))
    with pytest.raises(PermissionDenied, match="different administrator"):
        offboard_engineer(person.user, person)
    person.left_on = None
    offboard_engineer(ops, person)
    person.user = None
    person.left_on = person.start_date
    offboard_engineer(ops, person)


def test_invitation_cannot_recreate_access_to_an_offboarded_unlinked_profile(actors):
    person, ops = actors["employee"], actors["ops"]
    person.user = None
    person.email = "fictional-offboarded@example.com"
    person.save()
    invitation, token = issue_invitation(person.email, ["engineer"], ops)
    person.left_on = person.start_date
    person.save()
    with pytest.raises(ValidationError, match="Restore the engineer profile"):
        accept_invitation(token, "Fictional former colleague", "Fictional-only-x7#v9Qp2!")
    with pytest.raises(ValidationError, match="Restore the engineer profile"):
        issue_invitation(person.email, ["engineer"], ops)
    person.left_on = None
    person.is_active = False
    person.save()
    with pytest.raises(ValidationError, match="Restore the engineer profile"):
        issue_invitation(person.email, ["engineer"], ops)
    invitation.refresh_from_db()
    assert not invitation.accepted_at
    person.user = actors["engineer"]
    person.left_on = person.start_date
    offboard_engineer(ops, person)
    offboard_engineer(ops, person)
    assert not Engineer.objects.get(pk=person.pk).user_id
