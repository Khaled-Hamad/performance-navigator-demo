from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from teamscorecard.accounts.policy import require
from teamscorecard.core.defaults import setting
from teamscorecard.daylog.services import check_version
from teamscorecard.rules.repository import Repository
from teamscorecard.rules.workforce import current_cycle
from teamscorecard.scorecards.models import CoachingNote

from .models import PromotionEvidence


@transaction.atomic
def accept_evidence(user, pk, expected_version, accepted):
    row = PromotionEvidence.objects.visible_to(user).select_for_update().get(pk=pk)
    require(user, "accept", row)
    check_version(row, expected_version)
    row.status = "accepted" if accepted else "not_accepted"
    row.reviewed_by, row.reviewed_on = user, timezone.now().date()
    row.version += 1
    row.save()
    return row


@transaction.atomic
def panel_pack(user, engineer, panel_date, share=False):
    require(user, "write", engineer)
    require(user, "reviewer")
    if engineer.user_id == user.pk:
        raise PermissionDenied("An independent reviewer must prepare your panel pack.")
    result = Repository.readiness(engineer, timezone.now().date())
    title = f"Panel pack - {engineer.full_name} - {engineer.career_level or 'Unlevelled'} to {result['next_level'] or 'Complete'} - {current_cycle(timezone.now().date())}"
    body = [f"Readiness: {result['percent']}%"]
    body += [f"{'Met' if row['met'] else 'Open'}: {row['name']}" for row in result["checklist"]]
    body += [
        f"Certification: {c.exam_code} - {c.status} - {c.credential_url}"
        for c in engineer.certification_set.all()
    ]
    body += [
        f"Evidence: {e.description} - {e.status} - {e.link}" for e in engineer.promotionevidence_set.all()
    ]
    body.append("T-shape: area | self | validated | target")
    body.extend(
        f"{row['area']} | {row['self_level']} | {row['validated_level']} | {row['target_level']}"
        for row in Repository.profile_shape(engineer)
    )
    body.append("Track record: week | utilization | compliance | resolved | FCR | quality")
    body.extend(
        f"{row.week_start} | {row.utilization_pct} | {row.compliance_pct} | {row.cases_resolved} | {row.fcr_pct} | {row.quality_audit_pct}"
        for row in engineer.weeklyscorecard_set.order_by("-week_start")[:13]
    )
    body.append(setting("PANEL_RULES"))
    if len("\n".join(body)) > 20000:
        raise ValidationError(
            "The panel pack exceeds 20,000 characters; shorten the evidence descriptions before preparing it."
        )
    note, _ = CoachingNote.objects.update_or_create(
        engineer=engineer,
        title=title,
        type="development_plan",
        defaults={
            "author": user,
            "date": timezone.now().date(),
            "summary": "\n".join(body),
            "follow_up_date": panel_date,
            "shared_with_engineer": share,
            "updated_by": user,
        },
    )
    return note
