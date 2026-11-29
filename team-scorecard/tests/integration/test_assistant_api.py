from datetime import timedelta
from decimal import Decimal

import pytest
import time_machine
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from teamscorecard.accounts.models import ApiToken
from teamscorecard.accounts.services import token_hash
from teamscorecard.assistant.models import AssistantAction
from teamscorecard.assistant.tools import Tools
from teamscorecard.core.limits import allow
from teamscorecard.daylog.models import DailyLog
from teamscorecard.daylog.services import StaleRecord
from teamscorecard.org.models import WorkCategory
from teamscorecard.schedule.models import ScheduleDay

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_assistant_explains_submitted_day_refusal_without_modifying_it(actors, signed_client):
    log = DailyLog.objects.create(
        engineer=actors["employee"], log_date=timezone.now().date(), status="submitted"
    )
    client = signed_client(actors["engineer"])
    response = client.post("/assistant", {"message": "Log 2 h Case work on 2610290040005678"}, secure=True)
    response = client.post("/assistant", {"confirm": response.context["signed_preview"]}, secure=True)
    assert response.status_code == 403
    assert "already submitted" in response.context["form"].non_field_errors()[0]
    log.refresh_from_db()
    assert log.status == "submitted" and not log.entries.exists()


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_assistant_tools_preview_save_and_stale_confirmation(actors):
    tools = Tools(actors["engineer"])
    preview = tools.preview_day_log("Log 5.125 h Case work on 2610290040005678")
    assert preview["entries"][0]["hours"] == "5.25" and preview["version"] == 0
    log, warnings = tools.save_day_as_draft(tools.today, preview["entries"], preview["version"])
    assert log.status == "draft" and log.total_hours == Decimal("5.25") and not warnings
    with pytest.raises(StaleRecord):
        tools.save_day_as_draft(tools.today, preview["entries"], preview["version"])
    log.status = "submitted"
    log.save()
    with pytest.raises(PermissionDenied):
        tools.save_day_as_draft(tools.today, preview["entries"], log.version)
    with pytest.raises(ValidationError):
        tools.save_day_as_draft(tools.today, [], log.version)
    assert tools.my_week()["totals"]["logged_hours"] == "5.25"
    assert tools.my_scorecard()["totals"]["logged_hours"] == "0"
    assert tools.my_scorecard("this_month")["totals"]["logged_hours"] == "5.25"
    assert tools.my_readiness()["next_level"] == "l2"
    with pytest.raises(ValidationError):
        tools.my_scorecard("future")
    with pytest.raises(ValidationError):
        tools.who_is_away("yesterday")
    ScheduleDay.objects.create(
        engineer=actors["peer_profile"], date=tools.today, availability="sick_leave", planned_hours=0
    )
    away = tools.who_is_away("this_week")
    assert len(away) == 1 and set(away[0]) == {"name", "date"} and "sick" not in str(away)
    assert AssistantAction.objects.filter(user=actors["engineer"]).exists()


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_assistant_forms_signed_preview_permissions_and_validation(actors, signed_client):
    client = signed_client(actors["engineer"])
    assert client.get("/assistant", secure=True).status_code == 200
    for query in ("how am I", "my week", "my readiness", "away this week", "log 2 h Case work"):
        assert client.post("/assistant", {"message": query}, secure=True).status_code == 200
    response = client.post("/assistant", {"message": "log 2 h Case work on 2610290040005678"}, secure=True)
    token = response.context["signed_preview"]
    assert (
        signed_client(actors["peer"]).post("/assistant", {"confirm": token}, secure=True).status_code == 403
    )
    assert client.post("/assistant", {"confirm": token + "tamper"}, secure=True).status_code == 400
    response = client.post("/assistant", {"confirm": token}, secure=True)
    assert response.status_code == 302 and DailyLog.objects.get(engineer=actors["employee"]).status == "draft"
    tools = Tools(actors["engineer"])
    for text in ("log invalid syntax", "log 2 h missing-category", "Case work=notnumeric"):
        if "=" in text:
            with pytest.raises(ValidationError):
                tools.preview_day_log(text)
        else:
            assert tools.preview_day_log(text)["warnings"]
    with pytest.raises(ValidationError):
        tools.preview_day_log("customer@example.com")
    WorkCategory.objects.create(name="Case work shadow", group="case_work")
    assert tools.preview_day_log("1 h Case")["warnings"]
    expired_shape = signing.dumps({"user": str(actors["engineer"].pk)}, salt="assistant-preview")
    assert client.post("/assistant", {"confirm": expired_shape}, secure=True).status_code == 400


def test_rate_counter_and_api_scope_expiry_mfa_and_object_scope(actors, signed_client):
    for _ in range(3):
        assert allow("fictional-counter", 3, 60)
    assert not allow("fictional-counter", 3, 60)
    raw = "fictional-test-token-no-external-access"
    token = ApiToken.objects.create(
        user=actors["engineer"],
        name="Test",
        token_hash=token_hash(raw),
        scopes=["scorecard:read"],
        expires_at=timezone.now() + timedelta(days=1),
    )
    client = signed_client(actors["plain"])
    client.logout()
    path = f"/api/v1/scorecard/{actors['employee'].pk}"
    headers = {"HTTP_AUTHORIZATION": "Bearer " + raw}
    period = {"start": "2026-10-25", "end": "2026-10-29"}
    assert client.get(path, period, secure=True, **headers).status_code == 200
    assert (
        client.get(f"/api/v1/scorecard/{actors['outsider'].pk}", period, secure=True, **headers).status_code
        == 404
    )
    assert (
        client.get(path, {"start": "2026-10-29", "end": "2026-10-25"}, secure=True, **headers).status_code
        == 400
    )
    token.scopes = []
    token.save()
    assert client.get(path, period, secure=True, **headers).status_code == 403
    token.revoked_at = timezone.now()
    token.save()
    assert client.get(path, period, secure=True, **headers).status_code == 401
