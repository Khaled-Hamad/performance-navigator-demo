import json
import os
import subprocess
import sys
from pathlib import Path


def test_database_url_preserves_libpq_tls_options_and_password_file_lookup():
    settings_path = Path(__file__).parents[2] / "src" / "teamscorecard" / "core" / "settings.py"
    script = "import json,runpy,sys;print(json.dumps(runpy.run_path(sys.argv[1])['DATABASES']['default']))"
    env = {
        **os.environ,
        "APP_ENV": "development",
        "DJANGO_SECRET_KEY": "configuration-test-only",
        "DATABASE_URL": (
            "postgresql://fixture%2Breader@database.invalid:55439/score%20card"
            "?sslmode=verify-full&sslrootcert=%2Frun%2Fsecrets%2Fpostgres-ca.pem"
            "&channel_binding=require&connect_timeout=9"
        ),
    }
    result = subprocess.run(
        [sys.executable, "-c", script, str(settings_path)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    config = json.loads(result.stdout)
    assert config["NAME"] == "score card"
    assert config["USER"] == "fixture+reader"
    assert config["PASSWORD"] == ""
    assert str(config["PORT"]) == "55439"
    assert config["HOST"] == "database.invalid"
    assert config["OPTIONS"] == {
        "sslmode": "verify-full",
        "sslrootcert": "/run/secrets/postgres-ca.pem",
        "channel_binding": "require",
        "connect_timeout": "9",
    }
