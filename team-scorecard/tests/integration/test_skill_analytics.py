import pytest

from teamscorecard.org.models import Skill, SkillArea
from teamscorecard.skills.models import SkillRating
from tests.http import response_body

pytestmark = pytest.mark.django_db


def test_skill_dashboard_coverage_known_gaps_growth_filters_missing_cells_and_exports(actors, signed_client):
    area = SkillArea.objects.create(name="Analytics skill area")
    other_area = SkillArea.objects.create(name="Other analytics area")
    first = Skill.objects.create(name="Skill A", area=area, is_critical=True, min_coverage=2)
    second = Skill.objects.create(name="Skill B", area=area, min_coverage=1)
    third = Skill.objects.create(name="Skill C", area=other_area)
    Skill.objects.create(name="Hidden inactive skill", area=area, is_active=False)
    for person, skill, validated, target, self_level, growth in (
        (actors["employee"], first, 3, 4, 4, True),
        (actors["peer_profile"], first, 3, 3, None, False),
        (actors["employee"], second, 0, None, None, True),
        (actors["peer_profile"], second, 3, None, None, False),
        (actors["outsider"], first, 4, 4, None, False),
    ):
        SkillRating.objects.create(
            engineer=person,
            skill=skill,
            validated_level=validated,
            target_level=target,
            self_level=self_level,
            wants_to_grow=growth,
            development_action="=1+1" if growth else "",
        )
    client = signed_client(actors["manager"])
    response = client.get("/analytics/skills", secure=True)
    assert response.status_code == 200 and len(response.context["skills"]) == 3
    assert (
        response.context["single_points"]
        == response.context["skills_below_minimum"]
        == response.context["ratings_pending"]
        == 1
    )
    assert str(response.context["average_gap"]) == "0.500000"
    assert len(response.context["skill_matrix"]) == 3 and len(response.context["growth_wishes"]) == 2
    assert b'data-chart="skill-coverage"' in response_body(response)
    assert actors["outsider"].full_name.encode() not in response_body(
        response
    ) and b"Hidden inactive skill" not in response_body(response)
    cells = next(
        row for row in response.context["skill_matrix"] if row["engineer_id"] == str(actors["employee"].pk)
    )["cells"]
    assert next(cell for cell in cells if cell["skill_id"] == str(second.pk))["value"] == 0
    assert next(cell for cell in cells if cell["skill_id"] == str(third.pk))["value"] is None
    for table in ("summary", "matrix", "coverage", "gaps", "growth"):
        export = client.get("/analytics/skills", {"format": "csv", "table": table}, secure=True)
        assert export.status_code == 200 and actors["outsider"].full_name.encode() not in response_body(
            export
        )
        if table in {"gaps", "growth"}:
            assert b"'=1+1" in response_body(export)
    critical = client.get("/analytics/skills?critical=1", secure=True)
    assert len(critical.context["skills"]) == 1 and critical.context["skills"][0].id == str(first.pk)
    filtered = client.get("/analytics/skills", {"area": other_area.pk}, secure=True)
    assert len(filtered.context["skills"]) == 1 and filtered.context["average_gap"] is None
    for params in (
        {"team": actors["other_team"].pk},
        {"area": "invalid"},
        {"format": "csv", "table": "invalid"},
    ):
        assert client.get("/analytics/skills", params, secure=True).status_code == 400
    actors["peer_profile"].is_active = False
    actors["peer_profile"].save()
    assert client.get("/analytics/skills", secure=True).context["single_points"] == 1
    assert (
        client.get("/analytics/skills?include_left=1", secure=True).context["coverage_rows"][0]["proficient"]
        == 2
    )
    assert signed_client(actors["engineer"]).get("/analytics/skills", secure=True).status_code == 403
