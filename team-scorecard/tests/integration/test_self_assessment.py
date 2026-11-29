import pytest
from django.core.exceptions import ValidationError

from teamscorecard.org.models import Skill, SkillArea
from teamscorecard.skills.models import SkillRating
from teamscorecard.skills.services import assess_cell
from tests.http import response_body

pytestmark = pytest.mark.django_db


def test_missing_skills_are_read_only_until_an_explicit_assessment_and_reject_stale_creation(
    actors, signed_client
):
    area = SkillArea.objects.create(name="Self-assessment area")
    skill = Skill.objects.create(name="New self-assessment", area=area)
    client = signed_client(actors["engineer"])
    response = client.get("/my/skills", secure=True)
    assert response.status_code == 200 and not SkillRating.objects.exists()
    assert b'type="radio" name="self_level" value="0"' in response_body(response)
    assert b'type="reset"' in response_body(response) and b"Quarterly self-review due" in response_body(
        response
    )
    assert response.context["ratings"][0].pk is None
    payload = {"skill": skill.pk, "version": 0, "self_level": 3, "wants_to_grow": "on"}
    assert client.post("/my/skills", payload, secure=True).status_code == 302
    row = SkillRating.objects.get()
    assert row.self_level == 3 and row.wants_to_grow and row.assessed_on
    assert row.validated_level is None and row.target_level is None
    assert client.post("/my/skills", payload, secure=True).status_code == 409
    assert SkillRating.objects.count() == 1
    assert client.post("/my/skills", {"version": 0, "self_level": 2}, secure=True).status_code == 400
    alternate = Skill.objects.create(name="Another skill", area=area)
    assert (
        client.post(
            "/my/skills",
            {**payload, "id": row.pk, "skill": alternate.pk, "version": row.version},
            secure=True,
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/my/skills", {**payload, "id": row.pk, "version": row.version, "self_level": 0}, secure=True
        ).status_code
        == 302
    )
    row.refresh_from_db()
    assert row.self_level == 0
    assert (
        client.post(
            "/my/skills", {**payload, "id": row.pk, "version": row.version, "self_level": 5}, secure=True
        ).status_code
        == 400
    )


def test_assessment_service_enforces_owner_active_skill_and_creation_version(actors):
    area = SkillArea.objects.create(name="Assessment guard area")
    skill = Skill.objects.create(name="Assessment guard skill", area=area)
    person = actors["employee"]
    values = {"self_level": 2, "wants_to_grow": False}
    with pytest.raises(ValidationError, match="only be changed by the engineer"):
        assess_cell(actors["manager"], person, skill, 0, values)
    with pytest.raises(ValidationError, match="changed; reload"):
        assess_cell(actors["engineer"], person, skill, 1, values)
    assert not SkillRating.objects.exists()
    skill.is_active = False
    with pytest.raises(ValidationError, match="active skill"):
        assess_cell(actors["engineer"], person, skill, 0, values)
    skill.is_active = True
    area.is_active = False
    with pytest.raises(ValidationError, match="active skill"):
        assess_cell(actors["engineer"], person, skill, 0, values)


def test_mobile_more_menu_exposes_workspace_links_and_only_reviewers_get_review_links(actors, signed_client):
    own = signed_client(actors["engineer"]).get("/my/settings", secure=True)
    assert b'aria-label="More navigation"' in response_body(own) and b'href="/my/skills"' in response_body(
        own
    )
    assert b'href="/team/schedule"' in response_body(own) and b'href="/my/growth"' in response_body(own)
    assert b'href="/review"' not in response_body(own) and b'href="/skills/matrix"' not in response_body(own)
    reviewer = signed_client(actors["manager"]).get("/my/settings", secure=True)
    assert b'href="/review"' in response_body(reviewer) and b'href="/skills/matrix"' in response_body(
        reviewer
    )
