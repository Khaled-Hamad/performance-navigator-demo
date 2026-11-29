from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("core", "0003_appsetting_version_defaultsconfirmation_version")]
    operations = [
        migrations.RunSQL(
            "CREATE TABLE tsc_cache (cache_key varchar(255) PRIMARY KEY, value text NOT NULL, expires timestamptz NOT NULL);"
            "CREATE INDEX tsc_cache_expires ON tsc_cache(expires);",
            "DROP TABLE tsc_cache;",
        ),
    ]
