import logging
import secrets
import time
import uuid

from django.http import HttpResponse

logger = logging.getLogger("teamscorecard.request")


class SecurityEnvelope:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = str(uuid.uuid4())
        request.csp_nonce = secrets.token_urlsafe(24)
        started = time.monotonic()
        response = self.get_response(request)
        response["Content-Security-Policy"] = (
            "default-src 'self'; "
            f"script-src 'self' 'nonce-{request.csp_nonce}'; "
            "style-src 'self'; style-src-attr 'none'; img-src 'self' data:; "
            "font-src 'self'; connect-src 'self'; worker-src 'self'; manifest-src 'self'; "
            "frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'"
        )
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
        response["Cross-Origin-Opener-Policy"] = "same-origin"
        response["Cross-Origin-Resource-Policy"] = "same-origin"
        response["X-Request-ID"] = request.request_id
        response["Cache-Control"] = "no-store, private"
        logger.info(
            "request",
            extra={
                "request_id": request.request_id,
                "user_id": str(getattr(getattr(request, "user", None), "pk", "") or ""),
                "route": str(getattr(getattr(request, "resolver_match", None), "route", "unmatched")),
                "status": response.status_code,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            },
        )
        return response


def generic_error(request, exception=None, status=500):
    return HttpResponse(
        f"Unable to complete this request. Reference: {request.request_id}",
        status=status,
        content_type="text/plain",
    )


def bad_request(request, exception=None):
    return generic_error(request, exception, 400)


def forbidden(request, exception=None):
    return generic_error(request, exception, 403)


def not_found(request, exception=None):
    return generic_error(request, exception, 404)
