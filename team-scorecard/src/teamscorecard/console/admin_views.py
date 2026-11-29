from allauth.account.authentication import get_authentication_records
from allauth.mfa.models import Authenticator
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import Group
from django.core.exceptions import ImproperlyConfigured, PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import models
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from teamscorecard.accounts.models import Invitation, SecurityEvent, User
from teamscorecard.accounts.policy import ROLES, require
from teamscorecard.accounts.services import issue_invitation, locked_account, validate_account_change
from teamscorecard.core.defaults import DEFAULTS
from teamscorecard.core.exports import csv_response
from teamscorecard.core.forms import uuid_record
from teamscorecard.core.models import AppSetting, DefaultsConfirmation
from teamscorecard.jobs.models import JobRun, JobSetting
from teamscorecard.org.models import Engineer
from teamscorecard.rules.calendar import instant_offset


def reauthentication_required(request):
    import time

    require(request.user, "admin")
    if not any(
        item.get("reauthenticated") and time.time() - item["at"] < 600
        for item in get_authentication_records(request)
    ):
        raise PermissionDenied("Reauthenticate within ten minutes before changing sensitive configuration.")


@require_http_methods(["GET", "POST"])
def users(request):
    require(request.user, "admin")

    class InviteForm(forms.Form):
        email = forms.EmailField()
        roles = forms.MultipleChoiceField(choices=[(v, v.replace("_", " ").title()) for v in ROLES])

    form = InviteForm(request.POST or None)
    if request.method == "POST":
        reauthentication_required(request)
        action = request.POST.get("action", "invite")
        if action in {"roles", "deactivate", "activate", "reset_mfa", "revoke_sessions"}:
            target = uuid_record(User, request.POST.get("target"))
            with locked_account(target.pk) as target:
                roles = request.POST.getlist("roles")
                try:
                    validate_account_change(request.user, target, action, roles)
                except ValidationError as error:
                    return HttpResponse("; ".join(error.messages), status=400)
                if action == "roles":
                    target.groups.set([Group.objects.get_or_create(name=role)[0] for role in roles])
                elif action in {"activate", "deactivate"}:
                    target.is_active = action == "activate"
                    target.save(update_fields=["is_active"])
                elif action == "reset_mfa":
                    Authenticator.objects.filter(user=target).delete()
                from teamscorecard.accounts.services import revoke_sessions

                revoke_sessions(target)
                SecurityEvent.objects.create(
                    user=request.user, event="account_" + action, detail={"user_id": str(target.pk)}
                )
            messages.success(request, "Account updated; existing sessions invalidated.")
            return redirect("/console/admin/users")
        if action in {"resend", "revoke_invitation"}:
            invitation = uuid_record(Invitation, request.POST.get("target"), accepted_at__isnull=True)
            if action == "revoke_invitation":
                invitation.revoked_at = timezone.now()
                invitation.save(update_fields=["revoked_at"])
                SecurityEvent.objects.create(
                    user=request.user,
                    event="invitation_revoked",
                    detail={"invitation_id": str(invitation.pk)},
                )
                return redirect("/console/admin/users")
            form = InviteForm({"email": invitation.email, "roles": invitation.roles})
        elif action != "invite":
            return HttpResponse("Unknown account action.", status=400)
        if form.is_valid():
            try:
                row, token = issue_invitation(
                    form.cleaned_data["email"], form.cleaned_data["roles"], request.user
                )
                from django.core.mail import send_mail

                send_mail(
                    "You're invited to Team ScoreCard",
                    f"Accept your single-use invitation within 72 hours: {settings.APP_BASE_URL}/accounts/invitation/{token}",
                    settings.DEFAULT_FROM_EMAIL,
                    [row.email],
                )
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(request, "Invitation sent.")
                return redirect("/console/admin/users")
    return render(
        request,
        "admin/users.html",
        {
            "title": "Users & roles",
            "form": form,
            "users": User.objects.all(),
            "invitations": Invitation.objects.filter(accepted_at__isnull=True),
            "roles": ROLES,
        },
    )


@require_http_methods(["GET", "POST"])
def readiness(request):
    require(request.user, "admin")
    if request.method == "POST":
        reauthentication_required(request)
        key = request.POST.get("key")
        if key not in DEFAULTS:
            return HttpResponse("Unknown default.", status=400)
        row = AppSetting.objects.get(key=key)
        DefaultsConfirmation.objects.update_or_create(
            key=key,
            defaults={
                "confirmed_by": request.user,
                "value_snapshot": row.value,
            },
        )
        return redirect("/console/admin/readiness")
    checks = readiness_checks()
    return render(
        request,
        "admin/readiness.html",
        {
            "title": "Go-live readiness",
            "checks": checks,
            "defaults": AppSetting.objects.filter(key__in=DEFAULTS).order_by("key"),
        },
    )


def readiness_checks():
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    from teamscorecard.notify.models import PushSubscription
    from teamscorecard.notify.services import smtp_configuration_id

    now = timezone.now()

    def fresh(key, hours):
        value = AppSetting.objects.filter(key=key).values_list("value", flat=True).first()
        if not value:
            return False
        from datetime import datetime

        return instant_offset(now, hours=-hours) < datetime.fromisoformat(value) <= now

    admins = User.objects.filter(groups__name="ops_admin", is_active=True)
    two = (
        sum(Authenticator.objects.filter(user=u, type__in=["totp", "webauthn"]).count() >= 2 for u in admins)
        >= 2
    )
    return [
        ("Environment declared", settings.APP_ENV in {"development", "staging", "production"}),
        ("TLS-only configuration", settings.SECURE_SSL_REDIRECT and settings.SECURE_HSTS_SECONDS >= 31536000),
        (
            "Migrations applied",
            not MigrationExecutor(connection).migration_plan(
                MigrationExecutor(connection).loader.graph.leaf_nodes()
            ),
        ),
        ("Worker heartbeat within 15 minutes", fresh("worker_heartbeat", 0.25)),
        ("Physical backup within 26 hours", fresh("last_physical_backup", 26)),
        ("Verified WAL arrival within 15 minutes", fresh("last_wal_check", 0.25)),
        ("Physical WAL/PITR drill within 35 days", fresh("last_pitr_drill", 35 * 24)),
        ("At least two Ops Admins with two factors each", two),
        (
            "Engineers linked to accounts",
            not Engineer.objects.filter(is_active=True, user__isnull=True).exists(),
        ),
        (
            "SMTP configuration supplied",
            bool(settings.EMAIL_HOST and settings.DEFAULT_FROM_EMAIL and settings.OPS_MAILBOX),
        ),
        (
            "Channel test verified",
            AppSetting.objects.filter(
                key="email_test_verified",
                value__status="passed",
                value__smtp_configuration=smtp_configuration_id(),
            ).exists(),
        ),
        ("VAPID configuration supplied", bool(settings.VAPID_PRIVATE_KEY and settings.VAPID_PUBLIC_KEY)),
        ("At least one device opted into push", PushSubscription.objects.exists()),
        (
            "No sample data in production",
            settings.APP_ENV != "production" or not Engineer.objects.filter(is_sample=True).exists(),
        ),
        (
            "All defaults confirmed at their current value",
            all(
                DefaultsConfirmation.objects.filter(key=r.key, value_snapshot=r.value).exists()
                for r in AppSetting.objects.filter(key__in=DEFAULTS)
            ),
        ),
        (
            "Full CI acceptance evidence recorded",
            all(settings.DEPLOYED_IMAGES.values())
            and AppSetting.objects.filter(
                key="release_ci_verified",
                value__status="passed",
                value__images=settings.DEPLOYED_IMAGES,
            ).exists(),
        ),
    ]


@require_http_methods(["GET"])
def audit(request):
    reauthentication_required(request)
    from teamscorecard.daylog.models import DailyLog, TimeEntry
    from teamscorecard.schedule.models import LeaveRequest

    from .resources import RESOURCES

    sources: dict[str, tuple[type[models.Model], str]] = {
        "logs": (DailyLog, "Daily logs"),
        "entries": (TimeEntry, "Time entries"),
        "leave": (LeaveRequest, "Leave requests"),
        **{
            slug: (spec.model, spec.title)
            for slug, spec in RESOURCES.items()
            if getattr(spec.model, "events", None) is not None
        },
    }

    class HistoryLookup(forms.Form):
        row_source = forms.ChoiceField(
            choices=[(slug, title) for slug, (_, title) in sources.items()], label="Audited table"
        )
        record = forms.UUIDField(label="Record ID", help_text="Use the ID in its record URL.")

    lookup = HistoryLookup(request.GET if "row_source" in request.GET else None)
    if lookup.is_bound and lookup.is_valid():
        source = lookup.cleaned_data["row_source"]
        if source == "entries":
            events = getattr(TimeEntry(pk=lookup.cleaned_data["record"]), "events", None)
            if events is None:
                raise ImproperlyConfigured("Time-entry history requires its audit event stream.")
            event = events.only("daily_log").order_by("-pgh_created_at", "-pgh_id").first()
            if event is None:
                raise Http404("No retained time-entry history.")
            return redirect(
                f"/console/logs/{event.daily_log_id}?record_tab=history&entry={lookup.cleaned_data['record']}"
            )
        row = get_object_or_404(sources[source][0]._default_manager, pk=lookup.cleaned_data["record"])
        query = "tab=profile&record_tab=history" if source == "engineers" else "record_tab=history"
        return redirect(f"/console/{source}/{row.pk}?{query}")

    class AuditFilters(forms.Form):
        event = forms.ChoiceField(
            choices=[
                ("", "All"),
                *[
                    (value, value)
                    for value in SecurityEvent.objects.order_by("event")
                    .values_list("event", flat=True)
                    .distinct()
                ],
            ],
            required=False,
        )
        user = forms.ModelChoiceField(queryset=User.objects.all(), required=False)
        resource = forms.ChoiceField(
            choices=[
                ("", "All"),
                *{
                    **{slug: title for slug, (_, title) in sources.items()},
                    **{slug: spec.title for slug, spec in RESOURCES.items()},
                }.items(),
            ],
            required=False,
        )
        after = forms.DateTimeField(required=False)
        before = forms.DateTimeField(required=False)

    filters = AuditFilters(request.GET)
    rows = SecurityEvent.objects.order_by("-at", "-pk")
    valid = filters.is_valid() and (not lookup.is_bound or lookup.is_valid())
    if valid:
        data = filters.cleaned_data.copy()
        if data["after"] and data["before"] and data["after"] > data["before"]:
            filters.add_error("before", "The end must not precede the start.")
            valid = False
        for field in ("event", "user"):
            if data[field]:
                rows = rows.filter(**{field: data[field]})
        if data["resource"]:
            rows = rows.filter(detail__resource=data["resource"])
        if data["after"]:
            rows = rows.filter(at__gte=data["after"])
        if data["before"]:
            rows = rows.filter(at__lte=data["before"])
    if valid and request.GET.get("format") == "csv":
        return csv_response(
            request.user,
            "audit",
            ("at", "event", "user_id", "record_metadata"),
            ((row.at, row.event, row.user_id, row.detail) for row in rows.iterator(chunk_size=1000)),
        )
    page = Paginator(rows if valid else rows.none(), 50).get_page(request.GET.get("page"))
    return render(
        request,
        "admin/audit.html",
        {"title": "Audit log", "events": page, "page": page, "filters": filters, "lookup": lookup},
        status=200 if valid else 400,
    )


@require_http_methods(["GET", "POST"])
def channels(request):
    require(request.user, "admin")
    from teamscorecard.notify.models import Notification
    from teamscorecard.notify.services import notify, smtp_configuration_id

    configuration = smtp_configuration_id()
    tests = Notification.objects.filter(
        user=request.user,
        kind="Test",
        title="Team ScoreCard channel test",
        content__smtp_configuration=configuration,
        delivery__channel="email",
        delivery__status="sent",
        created_at__gte=instant_offset(timezone.now(), hours=-24),
    ).order_by("-created_at")

    class TestChoice(forms.ModelChoiceField):
        def label_from_instance(self, obj):
            return f"Channel test sent {obj.created_at:%Y-%m-%d %H:%M UTC}"

    class ReceiptForm(forms.Form):
        notification = TestChoice(queryset=tests, label="Delivered test")
        received = forms.BooleanField(label="I received this test in my actual SMTP inbox.")

    receipt = ReceiptForm()
    status = 200
    if request.method == "POST":
        reauthentication_required(request)
        action = request.POST.get("action", "send")
        if action == "confirm":
            receipt = ReceiptForm(request.POST)
            valid = receipt.is_valid()
            if not settings.EMAIL_HOST:
                receipt.add_error(None, "Configure the actual SMTP host before confirming receipt.")
                valid = False
            if valid:
                notification = receipt.cleaned_data["notification"]
                AppSetting.objects.update_or_create(
                    key="email_test_verified",
                    defaults={
                        "value": {
                            "status": "passed",
                            "smtp_configuration": configuration,
                            "notification": str(notification.pk),
                            "confirmed_by": str(request.user.pk),
                            "confirmed_at": timezone.now().isoformat(),
                        }
                    },
                )
                SecurityEvent.objects.create(
                    user=request.user,
                    event="smtp_receipt_confirmed",
                    detail={"notification": str(notification.pk)},
                )
                messages.success(
                    request, "Actual inbox receipt confirmed for the current SMTP configuration."
                )
                return redirect("/console/admin/channels")
            status = 400
        elif action == "send":
            notify(
                request.user,
                "Test",
                "Team ScoreCard channel test",
                "If this arrived, SMTP accepted the message. Confirm actual delivery with your mailbox.",
                "/my/settings",
                content={"smtp_configuration": configuration},
            )
            messages.success(
                request, "Channel test queued. Check job delivery and actual inbox receipt before confirming."
            )
        else:
            return HttpResponse("Choose a valid channel action.", status=400)
    return render(
        request,
        "admin/channels.html",
        {
            "title": "Channels",
            "smtp": bool(settings.EMAIL_HOST),
            "push": bool(settings.VAPID_PRIVATE_KEY),
            "chat": settings.CHAT_PROVIDER,
            "assistant": settings.ASSISTANT_ENABLED,
            "receipt": receipt,
        },
        status=status,
    )


@require_http_methods(["GET", "POST"])
def job_runs(request, pk=None):
    require(request.user, "admin")
    if request.method == "POST":
        reauthentication_required(request)
        from teamscorecard.org.models import SupportTeam

        class JobForm(forms.Form):
            code = forms.ChoiceField(choices=[(f"F{i}", f"F{i}") for i in range(1, 11) if i != 7])
            team = forms.ModelChoiceField(queryset=SupportTeam.objects.filter(is_active=True))
            date = forms.DateField()

        form = JobForm(request.POST)
        if not form.is_valid():
            return render(request, "form.html", {"form": form, "title": "Run a job"}, status=400)
        import uuid

        from teamscorecard.jobs.tasks import execute

        run = JobRun.objects.create(
            job_code=form.cleaned_data["code"],
            team=form.cleaned_data["team"],
            run_date=form.cleaned_data["date"],
            slot="manual-" + str(uuid.uuid4()),
        )
        execute.defer(run_id=str(run.pk))
        return redirect("/console/admin/jobs/runs")
    runs: models.QuerySet[JobRun] | list[JobRun] = JobRun.objects.order_by("-created_at")[:200]
    if pk is not None or request.GET.get("run"):
        try:
            identity = forms.UUIDField().clean(pk or request.GET["run"])
        except ValidationError as error:
            return HttpResponse("; ".join(error.messages), status=400)
        runs = [get_object_or_404(JobRun, pk=identity)]
    return render(
        request,
        "admin/jobs.html",
        {
            "title": "Job run history",
            "runs": runs,
            "settings": JobSetting.objects.all(),
        },
    )


@require_http_methods(["GET"])
def job_run(request, pk):
    return job_runs(request, pk=pk)


@require_http_methods(["GET", "POST"])
def tokens(request):
    reauthentication_required(request)
    import secrets

    from teamscorecard.accounts.models import ApiToken
    from teamscorecard.accounts.services import token_hash

    class TokenForm(forms.Form):
        user = forms.ModelChoiceField(queryset=User.objects.filter(is_active=True))
        name = forms.CharField(max_length=100)
        days = forms.IntegerField(min_value=1, max_value=90, initial=30)

    form = TokenForm(request.POST or None)
    raw = None
    if request.method == "POST":
        if request.POST.get("revoke"):
            token = uuid_record(ApiToken, request.POST["revoke"])
            token.revoked_at = timezone.now()
            token.save(update_fields=["revoked_at"])
            SecurityEvent.objects.create(
                user=request.user, event="api_token_revoked", detail={"token_id": str(token.pk)}
            )
            return redirect("/console/admin/tokens")
        if form.is_valid():
            raw = secrets.token_urlsafe(40)
            row = ApiToken.objects.create(
                user=form.cleaned_data["user"],
                name=form.cleaned_data["name"],
                scopes=["scorecard:read"],
                token_hash=token_hash(raw),
                expires_at=instant_offset(timezone.now(), form.cleaned_data["days"]),
            )
            SecurityEvent.objects.create(
                user=request.user, event="api_token_created", detail={"token_id": str(row.pk)}
            )
    return render(
        request,
        "admin/tokens.html",
        {
            "title": "API tokens",
            "form": form,
            "raw_token": raw,
            "tokens": ApiToken.objects.select_related("user").order_by("-created_at")[:100],
        },
    )
