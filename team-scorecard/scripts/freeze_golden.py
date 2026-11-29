"""Explicit maintainer tool; run only against a disposable migrated PostgreSQL database."""

# ruff: noqa: E402
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "teamscorecard.core.settings")
import django

django.setup()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
import time_machine
from golden.dataset import build, cases

from teamscorecard.org.models import Engineer
from teamscorecard.rules.repository import Repository

if Engineer.objects.exists():
    raise SystemExit(
        "Refusing to freeze over a database containing engineers. Use an empty disposable database."
    )
with time_machine.travel("2026-10-29 12:00:00+00:00", tick=False):
    rows = {}
    for engineer, start, end in cases(build()):
        key = f"{engineer.full_name}|{start}"
        rows[key] = Repository([engineer], start, end).score(engineer.pk).payload()
    target = Path(__file__).resolve().parents[1] / "tests" / "golden" / "2026-10-29.json"
    target.write_text(
        json.dumps({"frozen_today": "2026-10-29", "cases": rows}, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(f"Frozen {len(rows)} engineer-weeks in {target.name}; changes require independent review.")
