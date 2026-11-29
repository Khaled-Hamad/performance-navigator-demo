import json
from pathlib import Path

from django.core.management import BaseCommand, CommandError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models, transaction

from teamscorecard.org import models as org

MODELS: list[type[models.Model]] = [
    org.JobRole,
    org.ShiftTemplate,
    org.Workload,
    org.SkillArea,
    org.CertTrack,
    org.SupportTeam,
    org.WorkCategory,
    org.Skill,
    org.PublicHoliday,
    org.KpiTarget,
    org.LadderRequirement,
]


class Command(BaseCommand):
    help = "Export/import reference data by natural key, excluding accounts, people and secrets."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["export", "import"])
        parser.add_argument("path", type=Path)

    def handle(self, *args, **options):
        path = options["path"]
        if options["action"] == "export":
            data = []
            for model in MODELS:
                for obj in model._default_manager.all():
                    if isinstance(obj, org.KpiTarget) and obj.engineer_id:
                        continue
                    fields = {}
                    for field in model._meta.fields:
                        if field.name in {
                            "id",
                            "created_at",
                            "updated_at",
                            "created_by",
                            "updated_by",
                            "manager",
                            "technical_advisor",
                            "engineer",
                        }:
                            continue
                        value = getattr(obj, field.name)
                        fields[field.name] = (
                            {"name": value.name} if isinstance(field, models.ForeignKey) and value else value
                        )
                    data.append({"model": model._meta.model_name, "fields": fields})
            path.write_text(
                json.dumps({"format": 1, "rows": data}, cls=DjangoJSONEncoder, indent=2), encoding="utf-8"
            )
            self.stdout.write(f"Exported {len(data)} reference rows; accounts and secrets excluded.")
            return
        with transaction.atomic():
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload.get("format") != 1:
                raise CommandError("Unsupported reference format.")
            allowed = {model._meta.model_name: model for model in MODELS}
            for row in payload["rows"]:
                imported_model = allowed.get(row["model"])
                if imported_model is None:
                    raise CommandError("Non-reference model rejected.")
                values = row["fields"]
                for name, value in list(values.items()):
                    imported_field = imported_model._meta.get_field(name)
                    if name in {"id", "created_by", "updated_by", "manager", "technical_advisor", "engineer"}:
                        raise CommandError("Account or personal linkage is forbidden in reference imports.")
                    if isinstance(imported_field, models.ForeignKey) and value:
                        related = imported_field.related_model
                        if not isinstance(related, type) or not issubclass(related, models.Model):
                            raise CommandError("Unresolved reference relationship.")
                        values[name] = related._default_manager.get(name=value["name"])
                keys = (
                    ["office", "date", "name"]
                    if imported_model is org.PublicHoliday
                    else ["level", "name"]
                    if imported_model is org.LadderRequirement
                    else ["name"]
                )
                natural = {key: values.pop(key) for key in keys}
                obj, _ = imported_model._default_manager.update_or_create(**natural, defaults=values)
                obj.full_clean()
            self.stdout.write(f"Imported {len(payload['rows'])} reference rows transactionally.")
