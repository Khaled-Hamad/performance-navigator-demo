import hashlib
import secrets
from contextlib import contextmanager

from allauth.account.models import EmailAddress
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from django.db.models import F, Q
from django.utils import timezone

from teamscorecard.org.models import Engineer
from teamscorecard.rules.calendar import instant_offset

from .models import Invitation, SecurityEvent, User
from .policy import ROLES, require


@contextmanager
def locked_account(user_id):
    with transaction.atomic():
        lock_account_administration()
        yield User.objects.select_for_update().get(pk=user_id)


def lock_account_administration():
    if not connection.in_atomic_block:
        raise RuntimeError("Account administration requires a transaction.")
    with connection.cursor() as cursor:
        # Acquire before profile/account rows; serialize the minimum-admin count.
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [731205, 1])


def validate_account_change(actor, target, action, roles=()):
    if target.pk == actor.pk and action in {"deactivate", "reset_mfa", "roles"}:
        raise PermissionDenied("A different administrator must make this sensitive change.")
    if action == "roles" and (not roles or not set(roles) <= set(ROLES)):
        raise ValidationError("Choose at least one valid role.")
    if (
        target.is_active
        and (action == "deactivate" or action == "roles" and "ops_admin" not in roles)
        and target.groups.filter(name="ops_admin").exists()
        and User.objects.filter(is_active=True, groups__name="ops_admin").exclude(pk=target.pk).count() < 2
    ):
        raise ValidationError("Keep at least two active Ops Admins.")
    if (
        action == "activate"
        and Engineer.objects.filter(user=target)
        .filter(Q(is_active=False) | Q(left_on__isnull=False))
        .exists()
    ):
        raise ValidationError("Restore the engineer profile before activating this account.")


def offboard_engineer(actor, engineer):
    if not engineer.user_id or engineer.left_on is None and engineer.is_active:
        return
    require(actor, "admin")
    with locked_account(engineer.user_id) as target:
        if not target.is_active:
            return
        validate_account_change(actor, target, "deactivate")
        target.is_active = False
        target.save(update_fields=["is_active"])
        revoke_sessions(target)
        SecurityEvent.objects.create(
            user=actor,
            event="account_deactivate",
            detail={"user_id": str(target.pk), "reason": "engineer_offboarding"},
        )


def validate_invited_profile(email):
    profile = Engineer.objects.select_for_update().filter(email__iexact=email).first()
    if profile and (profile.left_on is not None or not profile.is_active):
        raise ValidationError("Restore the engineer profile before inviting this address.")


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


@transaction.atomic
def issue_invitation(email, roles, inviter=None):
    if not set(roles) <= set(ROLES) or not roles:
        raise ValidationError("Choose valid roles.")
    if User.objects.filter(email__iexact=email).exists():
        raise ValidationError("This email already has an account.")
    email = email.lower()
    lock = int.from_bytes(hashlib.sha256(("invitation:" + email).encode()).digest()[:8], signed=True)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock])
    validate_invited_profile(email)
    Invitation.objects.filter(email__iexact=email, accepted_at__isnull=True, revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )
    token = secrets.token_urlsafe(32)
    invitation = Invitation(
        email=email.lower(),
        roles=roles,
        invited_by=inviter,
        token_hash=token_hash(token),
        expires_at=instant_offset(timezone.now(), hours=72),
    )
    invitation.full_clean()
    invitation.save()
    SecurityEvent.objects.create(
        user=inviter, event="invitation_sent", detail={"invitation_id": str(invitation.pk)}
    )
    return invitation, token


@transaction.atomic
def accept_invitation(token, display_name, password):
    invitation = Invitation.objects.select_for_update().filter(token_hash=token_hash(token)).first()
    if (
        not invitation
        or invitation.accepted_at
        or invitation.revoked_at
        or invitation.expires_at <= timezone.now()
    ):
        raise ValidationError("This invitation is invalid or has expired.")
    validate_invited_profile(invitation.email)
    user = User(email=invitation.email, display_name=display_name)
    validate_password(password, user)
    user.set_password(password)
    user.full_clean()
    user.save()
    for role in invitation.roles:
        user.groups.add(Group.objects.get_or_create(name=role)[0])
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    Engineer.objects.filter(email__iexact=user.email, user__isnull=True).update(user=user)
    from teamscorecard.core.models import AppSetting

    if AppSetting.objects.filter(key="pilot_invitation_id", value=str(invitation.pk)).exists():
        from teamscorecard.org.models import SupportTeam

        SupportTeam.objects.filter(is_active=True).update(manager=user, technical_advisor=user)
    invitation.accepted_at = timezone.now()
    invitation.save()
    SecurityEvent.objects.create(user=user, event="invitation_accepted")
    return user


def revoke_sessions(user):
    User.objects.filter(pk=user.pk).update(security_version=F("security_version") + 1)
    user.refresh_from_db(fields=["security_version"])
