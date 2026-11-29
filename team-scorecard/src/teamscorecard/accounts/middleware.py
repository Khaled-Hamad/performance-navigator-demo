import time
from urllib.parse import urlencode

from allauth.mfa.models import Authenticator
from django.conf import settings
from django.contrib.auth import logout
from django.contrib.sessions.middleware import SessionMiddleware
from django.http import HttpResponseForbidden
from django.shortcuts import redirect


def _is_public_asset(path: str) -> bool:
    return path in {"/healthz", "/readyz", "/manifest.webmanifest", "/sw.js", "/offline"} or path.startswith(
        "/static/"
    )


class WorkspaceSessionMiddleware(SessionMiddleware):
    def process_request(self, request):
        if _is_public_asset(request.path):
            request.session = self.SessionStore()
        else:
            super().process_request(request)

    def process_response(self, request, response):
        # A late asset response must not clear the cookie issued by a concurrent login.
        if _is_public_asset(request.path):
            return response
        return super().process_response(request, response)


class AccessGate:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if _is_public_asset(request.path):
            return self.get_response(request)
        public = request.path.startswith("/accounts/")
        user = request.user
        if not user.is_authenticated:
            if not public and not request.path.startswith("/api/v1/"):
                return redirect(f"{settings.LOGIN_URL}?{urlencode({'next': request.get_full_path()})}")
            return self.get_response(request)
        now = time.time()
        session = request.session
        first = session.setdefault("tsc_started", now)
        last = session.get("tsc_seen", now)
        version = session.setdefault("security_version", user.security_version)
        if (
            now - first > settings.SESSION_MAX_HOURS * 3600
            or now - last > settings.SESSION_IDLE_MINUTES * 60
            or version != user.security_version
            or not user.is_active
        ):
            logout(request)
            return redirect(settings.LOGIN_URL)
        session["tsc_seen"] = now
        if not public:
            from .policy import managed_teams

            user._request_role_names = frozenset(user.groups.values_list("name", flat=True))
            user._request_team_ids = frozenset(managed_teams(user).values_list("pk", flat=True))
            primary = Authenticator.objects.filter(user=user, type__in=["totp", "webauthn"])
            if not primary.exists():
                return redirect("/accounts/2fa/")
            if "ops_admin" in user._request_role_names:
                if primary.count() < 2:
                    return redirect("/accounts/2fa/")
            if request.path.startswith("/console/admin/"):
                # allauth records authenticated events only after an actual authentication.
                events = session.get("account_authentication_methods", [])
                if not any(item.get("reauthenticated") and now - item.get("at", 0) <= 600 for item in events):
                    if request.method != "GET":
                        return HttpResponseForbidden("Reauthenticate before this sensitive action.")
                    return redirect("/accounts/reauthenticate/?next=" + request.path)
        return self.get_response(request)
