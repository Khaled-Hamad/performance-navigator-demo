from datetime import date

import pytest
import time_machine

from teamscorecard.daylog.services import save_day
from tests.http import response_body

pytestmark = pytest.mark.django_db


def submit(actors, person, day, *, blockers=""):
    return save_day(
        person.user,
        person,
        day,
        0,
        {"cases_resolved": 2, "fcr_cases": 1},
        [{"category_id": str(actors["category"].pk), "hours": "8", "case_number": "2610290040005678"}],
        blockers=blockers,
        submit=True,
    )[0]


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_log_views_sort_csv_and_native_team_dates(actors, signed_client):
    log = submit(actors, actors["employee"], date(2026, 10, 28))
    submit(actors, actors["outsider"], date(2026, 10, 28))
    client = signed_client(actors["manager"])
    for view in ("submitted", "week", "month", "all"):
        response = client.get(f"/console/logs?view={view}", secure=True)
        assert response.status_code == 200 and [row.pk for row in response.context["logs"]] == [log.pk]
    for view in ("today", "returned", "drafts", "approved", "exceptions"):
        assert len(client.get(f"/console/logs?view={view}", secure=True).context["logs"]) == 0
    response = client.get("/console/logs?view=week&search=colleague&sort=fcr&format=csv", secure=True)
    assert response.status_code == 200 and b"Resolved on first contact" in response_body(response)
    assert actors["outsider"].full_name.encode() not in response_body(response)
    assert client.get("/console/logs?view=unknown", secure=True).status_code == 400
    assert client.get("/console/logs?sort=engineer__email", secure=True).status_code == 400
    assert client.get(f"/console/logs?team={actors['other_team'].pk}", secure=True).status_code == 400
    assert client.get("/console/logs?search=" + "x" * 101, secure=True).status_code == 400
    leader = signed_client(actors["leadership"]).get("/console/logs", secure=True)
    assert b"Approve selected" not in response_body(leader) and b'name="selected"' not in response_body(
        leader
    )


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_clean_bulk_skips_flags_blocking_and_stale_but_selected_can_approve_nonblocking(
    actors, signed_client
):
    clean = submit(actors, actors["employee"], date(2026, 10, 28))
    flagged = submit(actors, actors["peer_profile"], date(2026, 10, 28), blockers="Need a reviewer check-in.")
    invalid = submit(actors, actors["employee"], date(2026, 10, 27))
    invalid.entries.update(case_number="")
    stale = submit(actors, actors["peer_profile"], date(2026, 10, 27))
    client = signed_client(actors["manager"])
    queue = client.get("/review?view=clean", secure=True)
    assert {row["log"].pk for row in queue.context["queue_rows"]} == {clean.pk, stale.pk}
    needs = client.get("/review?view=needs", secure=True)
    assert {row["log"].pk for row in needs.context["queue_rows"]} == {flagged.pk, invalid.pk}
    assert needs.context["log_count"] == 4 and needs.context["leave_count"] == 0
    response = client.post(
        "/review",
        {
            "action": "approve_clean",
            "selected": [
                f"{clean.pk}:{clean.version}",
                f"{flagged.pk}:{flagged.version}",
                f"{invalid.pk}:{invalid.version}",
                f"{stale.pk}:{stale.version + 1}",
            ],
        },
        secure=True,
    )
    assert response.status_code == 302
    clean.refresh_from_db()
    flagged.refresh_from_db()
    invalid.refresh_from_db()
    stale.refresh_from_db()
    assert clean.status == "approved" and {flagged.status, invalid.status, stale.status} == {"submitted"}
    messages = response_body(client.get("/review", secure=True))
    assert b"Reviewed 1 logs" in messages and b"required" in messages and b"reload" in messages
    assert (
        client.post(
            "/review",
            {"action": "approve_selected", "selected": [f"{flagged.pk}:{flagged.version}"]},
            secure=True,
        ).status_code
        == 302
    )
    flagged.refresh_from_db()
    assert flagged.status == "approved"
    assert (
        client.post(
            "/review",
            {
                "action": "return",
                "comment": "Please correct the case number.",
                "selected": [f"{invalid.pk}:{invalid.version}"],
            },
            secure=True,
        ).status_code
        == 302
    )
    invalid.refresh_from_db()
    assert invalid.status == "returned"


@pytest.mark.parametrize(
    "role,expected", [("engineer", 403), ("peer", 403), ("leadership", 403), ("manager", 302), ("ops", 302)]
)
@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_bulk_action_role_matrix(actors, signed_client, role, expected):
    row = submit(actors, actors["employee"], date(2026, 10, 28))
    response = signed_client(actors[role]).post(
        "/review", {"action": "approve_selected", "selected": [f"{row.pk}:{row.version}"]}, secure=True
    )
    assert response.status_code == expected
    row.refresh_from_db()
    assert row.status == ("approved" if expected == 302 else "submitted")


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_self_outside_scope_and_invalid_bulk_tokens_roll_back_other_changes(actors, signed_client):
    clean = submit(actors, actors["employee"], date(2026, 10, 28))
    own = submit(actors, actors["manager_profile"], date(2026, 10, 28))
    outsider = submit(actors, actors["outsider"], date(2026, 10, 28))
    client = signed_client(actors["manager"])
    for token, expected in (
        (f"{own.pk}:{own.version}", 403),
        (f"{outsider.pk}:{outsider.version}", 404),
        ("invalid", 302),
    ):
        assert (
            client.post(
                "/review",
                {"action": "approve_selected", "selected": [f"{clean.pk}:{clean.version}", token]},
                secure=True,
            ).status_code
            == expected
        )
        clean.refresh_from_db()
        assert clean.status == "submitted"
    assert client.post("/review", {"action": "approve_selected"}, secure=True).status_code == 400
    assert client.post("/review", {"action": "invalid", "selected": ["bad"]}, secure=True).status_code == 400
    assert client.get("/review?view=unknown", secure=True).status_code == 400
    assert client.get("/review?tab=unknown", secure=True).status_code == 400
    assert client.get(f"/review?team={actors['other_team'].pk}", secure=True).status_code == 400
    assert own.pk not in {row["log"].pk for row in client.get("/review", secure=True).context["queue_rows"]}


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_review_record_moves_to_next_eligible_log_and_retains_team(actors, signed_client):
    first = submit(actors, actors["employee"], date(2026, 10, 26))
    following = submit(actors, actors["peer_profile"], date(2026, 10, 27))
    client = signed_client(actors["manager"])
    query = f"queue=1&team={actors['team'].pk}&view=clean"
    response = client.post(
        f"/console/logs/{first.pk}?{query}",
        {
            "action": "approve",
            "version": first.version,
            "comment": "",
        },
        secure=True,
    )
    assert response.status_code == 302 and response.url.startswith(f"/console/logs/{following.pk}?queue=1")
    response = client.post(
        response.url,
        {
            "action": "return",
            "version": following.version,
            "comment": "Check the split.",
        },
        secure=True,
    )
    assert response.status_code == 302 and response.url.startswith("/review?view=clean")
    assert str(actors["team"].pk) in response.url
    assert (
        client.get(
            f"/console/logs/{first.pk}?queue=1&team={actors['other_team'].pk}", secure=True
        ).status_code
        == 400
    )
