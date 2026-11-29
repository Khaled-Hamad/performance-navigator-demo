from datetime import date
from uuid import UUID

from allauth.mfa.models import Authenticator
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import NinjaAPI
from ninja.errors import HttpError
from ninja.security import HttpBearer

from teamscorecard.accounts.models import ApiToken
from teamscorecard.accounts.policy import has_role
from teamscorecard.accounts.services import token_hash
from teamscorecard.org.models import Engineer
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.workforce import leave_range_allowed


class TokenAuth(HttpBearer):
    def authenticate(self, request, token):
        row = (
            ApiToken.objects.select_related("user")
            .filter(
                token_hash=token_hash(token),
                revoked_at__isnull=True,
                expires_at__gt=timezone.now(),
                user__is_active=True,
            )
            .first()
        )
        if not row:
            return None
        from teamscorecard.core.limits import allow

        if not allow("api:" + str(row.pk), 120, 60):
            raise HttpError(429, "API rate limit reached. Try again later.")
        factors = Authenticator.objects.filter(user=row.user, type__in=["totp", "webauthn"]).count()
        if factors < (2 if has_role(row.user, "ops_admin") else 1):
            return None
        row.last_used_at = timezone.now()
        row.save(update_fields=["last_used_at"])
        request.user = row.user
        return row


api = NinjaAPI(title="Team ScoreCard API", version="1.0", auth=TokenAuth(), docs_url=None, openapi_url=None)


@api.get("/scorecard/{engineer_id}")
def scorecard(request, engineer_id: UUID, start: date, end: date):
    if "scorecard:read" not in request.auth.scopes:
        return api.create_response(request, {"detail": "Token scope denied."}, status=403)
    if not leave_range_allowed(start, end, 366):
        return api.create_response(request, {"detail": "Choose a range of at most 366 days."}, status=400)
    engineer = get_object_or_404(
        Engineer.objects.visible_to(request.user).select_related("team"), pk=engineer_id
    )
    return Repository([engineer], start, end).score(engineer.pk).payload()
