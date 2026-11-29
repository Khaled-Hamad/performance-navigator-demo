from datetime import date

import pytest
import time_machine

from teamscorecard.career.models import Certification
from teamscorecard.org.models import CertTrack
from teamscorecard.rules.engine import divide
from tests.http import response_body

pytestmark = pytest.mark.django_db


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_renewal_filters_dashboard_scoped_table_exports_and_invalid_inputs(actors, signed_client):
    person, other = actors["employee"], actors["outsider"]
    track = CertTrack.objects.create(name="Fictional renewal track")
    for engineer, code, due, partner in (
        (person, "FIX-1", date(2026, 11, 28), True),
        (person, "FIX-2", date(2026, 12, 28), False),
        (actors["peer_profile"], "OLD-1", date(2026, 10, 28), False),
        (other, "OUTSIDE-SCOPE", None, True),
    ):
        Certification.objects.create(
            engineer=engineer,
            exam_code=code,
            title="=1+1",
            track=track,
            status="earned",
            tier="associate",
            renewal_due=due,
            partner_skilling=partner,
            exam_retiring=partner,
        )
    client = signed_client(actors["manager"])
    response = client.get("/analytics/certifications", secure=True)
    assert response.status_code == 200 and response.context["active_count"] == 2
    assert response.context["overdue"] == 1 and len(response.context["due"]) == 2
    assert response.context["certified_percent"] == divide(1, response.context["population_count"], 100)
    assert response.context["partner_engineers"] == 1 and b"OUTSIDE-SCOPE" not in response_body(response)
    assert b"Certifications by tier per team" in response_body(
        response
    ) and b"Who holds a retiring exam" in response_body(response)
    selected = {"team": actors["team"].pk, "tier": "associate", "track": track.pk, "partner": "yes"}
    filtered = client.get("/analytics/certifications", selected, secure=True)
    assert filtered.context["active_count"] == 1 and b"FIX-2" not in response_body(filtered)
    for export in ("certifications", "renewals", "coverage", "tiers", "retiring"):
        result = client.get(
            "/analytics/certifications", {**selected, "format": "csv", "export": export}, secure=True
        )
        assert result.status_code == 200 and result["Content-Type"] == "text/csv; charset=utf-8"
        assert b"OUTSIDE-SCOPE" not in response_body(result) and b"FIX-2" not in response_body(result)
        if export in {"certifications", "renewals", "retiring"}:
            assert b"'=1+1" in response_body(result)
    assert b'name="weeks"' not in response_body(response)
    for params in ({"tier": "invalid"}, {"track": "invalid"}, {"partner": "invalid"}, {"export": "invalid"}):
        assert client.get("/analytics/certifications", params, secure=True).status_code == 400
    assert (
        client.get("/analytics/certifications", {"partner": "no"}, secure=True).context["active_count"] == 1
    )
    assert signed_client(actors["engineer"]).get("/analytics/certifications", secure=True).status_code == 403
