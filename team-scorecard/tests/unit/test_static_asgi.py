import asyncio
import warnings

import pytest
from django.apps import apps
from django.http import HttpResponse
from django.template import Template
from django.template.loader import get_template
from django.template.loaders.filesystem import Loader
from django.test import AsyncRequestFactory, RequestFactory

from teamscorecard.core.static import StaticMiddleware

pytestmark = pytest.mark.django_db(transaction=True)


def test_first_workspace_request_uses_compiled_templates_without_startup_rendering(settings, monkeypatch):
    settings.TEMPLATES = list(settings.TEMPLATES)

    def unexpected_render(*args, **kwargs):
        pytest.fail("Startup must compile templates without rendering request content.")

    def unexpected_read(*args, **kwargs):
        pytest.fail("A primary workspace template was not compiled before the first request.")

    with monkeypatch.context() as patch:
        patch.setattr(Template, "render", unexpected_render)
        apps.get_app_config("core").ready()
    with monkeypatch.context() as patch:
        patch.setattr(Loader, "get_contents", unexpected_read)
        for name in ("myday/home.html", "analytics/report.html", "base.html", "components/nav_icon.html"):
            get_template(name)


@pytest.mark.parametrize("asgi", [False, True])
@pytest.mark.parametrize("method", ["get", "head"])
def test_static_serving_preserves_bytes_headers_and_no_iterator_warning(tmp_path, settings, asgi, method):
    settings.STATIC_ROOT = tmp_path
    settings.WHITENOISE_AUTOREFRESH = False
    settings.WHITENOISE_USE_FINDERS = False
    payload = b"const fixture = 1;\n" * 1000
    (tmp_path / "fixture.js").write_bytes(payload)
    middleware = StaticMiddleware(lambda request: HttpResponse(status=404))
    factory = AsyncRequestFactory() if asgi else RequestFactory()
    response = middleware(getattr(factory, method)("/static/fixture.js"))
    assert response.status_code == 200
    assert int(response["Content-Length"]) == len(payload)
    assert "ETag" in response and "Last-Modified" in response
    assert response.is_async is asgi

    async def collect():
        return b"".join([part async for part in response])

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        content = asyncio.run(collect()) if asgi else b"".join(response)
    assert content == (payload if method == "get" else b"")
    response.close()
    assert response.closed


def test_asgi_range_and_conditional_requests_stay_exact(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    settings.WHITENOISE_AUTOREFRESH = False
    settings.WHITENOISE_USE_FINDERS = False
    payload = b"0123456789"
    (tmp_path / "fixture.js").write_bytes(payload)
    middleware = StaticMiddleware(lambda request: HttpResponse(status=404))
    factory = AsyncRequestFactory()
    response = middleware(factory.get("/static/fixture.js", headers={"Range": "bytes=2-5"}))

    async def collect():
        return b"".join([part async for part in response])

    assert response.status_code == 206 and response["Content-Range"] == "bytes 2-5/10"
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert asyncio.run(collect()) == b"2345"
    etag = response["ETag"]
    response.close()
    cached = middleware(factory.get("/static/fixture.js", headers={"If-None-Match": etag}))

    async def collect_cached():
        return b"".join([part async for part in cached])

    assert cached.status_code == 304 and asyncio.run(collect_cached()) == b""
    cached.close()


def test_asgi_static_first_chunk_is_bounded_and_disconnect_closes_file(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    settings.WHITENOISE_AUTOREFRESH = False
    settings.WHITENOISE_USE_FINDERS = False
    payload = b"x" * 200000
    (tmp_path / "large.js").write_bytes(payload)
    middleware = StaticMiddleware(lambda request: HttpResponse(status=404))
    response = middleware(AsyncRequestFactory().get("/static/large.js"))
    stream = next(closer.__self__ for closer in response._resource_closers if hasattr(closer, "__self__"))

    async def first():
        iterator = response.__aiter__()
        chunk = await anext(iterator)
        assert chunk == payload[: response.block_size]
        assert stream.tell() == response.block_size
        await iterator.aclose()

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        asyncio.run(first())
    response.close()
    assert stream.closed
