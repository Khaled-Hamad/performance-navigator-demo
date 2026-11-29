import csv
from html.parser import HTMLParser
from io import StringIO
from urllib.parse import parse_qs, urlsplit

import pytest
import time_machine

from teamscorecard.notify.models import ReminderLog
from teamscorecard.org.models import Engineer
from teamscorecard.skills.models import SkillRating
from tests.http import response_body

pytestmark = pytest.mark.django_db


class Links(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.queries = []
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href", "")
            if href.startswith("?"):
                self.queries.append(parse_qs(urlsplit(href).query))


def test_scoped_name_search_and_navigation_preserve_filters_and_sort(actors, signed_client):
    Engineer.objects.bulk_create(
        [
            Engineer(
                full_name=f"List fixture {index:02}",
                email=f"list-{index}@example.com",
                team=actors["team"],
                job_role=actors["employee"].job_role,
            )
            for index in range(53)
        ]
    )
    actors["outsider"].full_name = "List fixture outside scope"
    actors["outsider"].save()
    client = signed_client(actors["manager"])
    filters = {"search": "List fixture", "sort": "full_name"}
    response = client.get("/console/engineers", filters, secure=True)
    assert response.status_code == 200 and response.context["page"].paginator.count == 53
    content = response_body(response).decode()
    assert "Full name" in content and "Fullname" not in content
    queries = Links(content).queries
    assert {"search": ["List fixture"], "sort": ["full_name"], "page": ["2"]} in queries
    assert {"search": ["List fixture"], "sort": ["full_name"], "format": ["csv"]} in queries
    assert {"search": ["List fixture"], "sort": ["-full_name"]} in queries
    export = client.get("/console/engineers", {**filters, "format": "csv"}, secure=True)
    rows = list(csv.reader(StringIO(response_body(export).decode())))
    assert len(rows) == 54 and "List fixture outside scope" not in response_body(export).decode()
    descending = client.get("/console/engineers", {**filters, "sort": "-full_name"}, secure=True)
    assert descending.context["rows"][0][1][0] == "List fixture 52"


@time_machine.travel("2026-10-29 12:00:00+00:00", tick=False)
def test_system_reminder_and_rating_lists_are_scoped_and_never_editable(actors, signed_client):
    from teamscorecard.org.models import Skill, SkillArea

    own = ReminderLog.objects.create(
        engineer=actors["employee"], date="2026-10-29", reminder_type="daily", channel="email", result="sent"
    )
    other = ReminderLog.objects.create(
        engineer=actors["outsider"], date="2026-10-29", reminder_type="daily", channel="email", result="sent"
    )
    skill = Skill.objects.create(name="List skill", area=SkillArea.objects.create(name="List area"))
    rating = SkillRating.objects.create(engineer=actors["employee"], skill=skill, self_level=2)
    for role, expected in (("engineer", 403), ("manager", 200), ("leadership", 200), ("ops", 200)):
        client = signed_client(actors[role])
        response = client.get("/console/reminders", secure=True)
        assert response.status_code == expected
        if expected == 200:
            ids = {identity for identity, _ in response.context["rows"]}
            assert own.pk in ids and (other.pk in ids) == (role in {"ops", "leadership"})
            assert response.context["can_create"] is False
            assert client.get("/console/reminders?new=1", secure=True).status_code == 403
            assert (
                client.post(f"/console/reminders/{own.pk}", {"detail": "tamper"}, secure=True).status_code
                == 403
            )
            form = client.get(f"/console/skill-ratings/{rating.pk}", secure=True)
            assert form.status_code == 200 and form.context["editable"] is False
            assert (
                client.post(
                    f"/console/skill-ratings/{rating.pk}", {"validated_level": 4}, secure=True
                ).status_code
                == 403
            )
    rating.refresh_from_db()
    assert rating.validated_level is None
