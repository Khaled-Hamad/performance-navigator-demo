from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def manifest(request):
    return JsonResponse(
        {
            "id": "/",
            "name": "Team ScoreCard",
            "short_name": "ScoreCard",
            "start_url": "/my",
            "display": "standalone",
            "background_color": "#f1f4f8",
            "theme_color": "#16243b",
            "icons": [
                {
                    "src": "/static/icons/icon.svg",
                    "sizes": "any",
                    "type": "image/svg+xml",
                    "purpose": "any maskable",
                }
            ],
        },
        content_type="application/manifest+json",
    )


@require_GET
def service_worker(request):
    response = HttpResponse(
        (settings.BASE_DIR / "src/teamscorecard/static/js/sw.js").read_text(),
        content_type="application/javascript",
    )
    response["Service-Worker-Allowed"] = "/"
    return response


@require_GET
def offline(request):
    return HttpResponse(
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Offline</title></head><body><h1>You\'re offline</h1><p>Your personal data is never cached. Reconnect to use Team ScoreCard.</p></body></html>'
    )
