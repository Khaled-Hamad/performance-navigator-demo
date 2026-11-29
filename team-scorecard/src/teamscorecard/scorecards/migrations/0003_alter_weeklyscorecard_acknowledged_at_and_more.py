from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("scorecards", "0002_remove_coachingnote_insert_insert_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="weeklyscorecard",
            name="acknowledged_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="weeklyscorecard",
            name="backlog_end",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
    ]
