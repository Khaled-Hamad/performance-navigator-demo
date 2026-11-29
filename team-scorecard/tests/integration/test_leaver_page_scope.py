from datetime import date

import pytest
import time_machine

from tests.http import response_body


@pytest.mark.django_db
@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
@pytest.mark.parametrize("page", ["overview", "schedule", "skills", "data-quality"])
def test_current_team_page_switch_restores_left_people_without_cross_team_disclosure(
    actors, signed_client, page
):
    former = actors["peer_profile"]
    former.is_active = False
    former.left_on = date(2026, 10, 22)
    former.save()
    client = signed_client(actors["manager"])
    normal = client.get(f"/analytics/{page}", secure=True)
    historical = client.get(f"/analytics/{page}?include_left=1", secure=True)
    assert normal.status_code == historical.status_code == 200
    assert former.full_name.encode() not in response_body(normal)
    assert former.full_name.encode() in response_body(historical)
    assert actors["outsider"].full_name.encode() not in response_body(historical)


@pytest.mark.django_db
@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_historical_pages_and_engineer_360_keep_left_people(actors, signed_client):
    former = actors["peer_profile"]
    former.is_active = False
    former.left_on = date(2026, 10, 22)
    former.save()
    client = signed_client(actors["manager"])
    for target in (
        "/analytics/time",
        "/analytics/cases",
        f"/analytics/engineer/{former.pk}",
        f"/analytics/engineer-360?engineer={former.pk}",
        f"/console/engineers/{former.pk}",
    ):
        response = client.get(target, secure=True)
        assert response.status_code == 200 and former.full_name.encode() in response_body(response)
        assert actors["outsider"].full_name.encode() not in response_body(response)
