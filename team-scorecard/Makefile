PYTHON ?= python
UV ?= uv
ARGS ?=
BACKUP_COMPOSE_FILE ?= deploy/compose.s3.yaml
export COMPOSE_FILE := compose.yaml:$(BACKUP_COMPOSE_FILE)
.PHONY: sync dev bootstrap sample-data remove-sample-data verify-vendor test lint types security sbom ci ci-python ci-external build build-database build-database-alpine deploy upgrade backup restore-drill logical-restore-drill
sync:
	$(UV) sync --frozen --all-groups
dev:
	COMPOSE_FILE="$(COMPOSE_FILE):compose.dev.yaml" docker compose up -d --wait
bootstrap:
	$(UV) run --frozen python manage.py tsc_bootstrap $(ARGS)
sample-data:
	$(UV) run --frozen python manage.py tsc_bootstrap --sample-data $(ARGS)
remove-sample-data:
	$(UV) run --frozen python manage.py tsc_remove_sample_data
verify-vendor:
	$(UV) run --frozen python scripts/vendor.py --verify
test:
	$(UV) run --frozen pytest -m "not load" --cov --cov-report=xml:artifacts/coverage.xml --cov-report=json:artifacts/coverage.json --cov-report=term-missing --cov-fail-under=85 --junitxml=artifacts/pytest.xml
	$(UV) run --frozen python scripts/check_coverage.py
	$(UV) run --frozen python -m scripts.check_acceptance_inventory
	$(UV) run --frozen pytest -m load
lint:
	$(UV) run --frozen ruff check src tests scripts ci
	$(UV) run --frozen ruff format --check src tests scripts ci
types:
	$(UV) run --frozen mypy
security:
	$(UV) run --frozen bandit -r src ci -ll
	SEMGREP_ENABLE_VERSION_CHECK=0 SEMGREP_SEND_METRICS=off $(UV) run --frozen semgrep --test --config .semgrep.yml tests/scanners/rules/guards.py --metrics off --disable-version-check
	SEMGREP_ENABLE_VERSION_CHECK=0 SEMGREP_SEND_METRICS=off $(UV) run --frozen semgrep scan --config .semgrep.yml --metrics off --disable-version-check --error --strict src scripts ci
	$(UV) export --frozen --all-groups --no-emit-project --format requirements-txt --output-file artifacts/audit-requirements.txt --quiet
	$(UV) run --frozen pip-audit --disable-pip --require-hashes --strict -r artifacts/audit-requirements.txt
sbom:
	mkdir -p artifacts
	$(UV) run --frozen cyclonedx-py environment --output-file artifacts/sbom.cdx.json
ci-python: lint types
	$(UV) run --frozen python manage.py check --deploy --fail-level WARNING
	$(UV) run --frozen python manage.py makemigrations --check --dry-run
	$(UV) run --frozen python scripts/vendor.py --verify
	$(MAKE) test security sbom
ci-external:
	$(PYTHON) scripts/release_gates.py
ci: ci-python ci-external
build:
	docker build --build-arg PYTHON_IMAGE="$${PYTHON_IMAGE:?Set an immutable base image}" --build-arg PYTHON_PACKAGE_INDEX="$${PYTHON_PACKAGE_INDEX:-https://pypi.org/simple/}" -t teamscorecard:release .
build-database:
	docker build --file deploy/Dockerfile.postgres --build-arg POSTGRES_IMAGE="$${POSTGRES_IMAGE:?Set an immutable PostgreSQL 16 Debian base image}" --build-arg PGBACKREST_DEBIAN_VERSION="$${PGBACKREST_DEBIAN_VERSION:?Pin the signed Debian package version}" -t teamscorecard-postgres:release .
build-database-alpine:
	docker build --file deploy/Dockerfile.alpine --build-arg POSTGRES_IMAGE="$${POSTGRES_IMAGE:?Set an immutable PostgreSQL 16 Alpine base image}" -t teamscorecard-postgres:release .
deploy:
	docker compose config --quiet
	docker compose pull
	docker compose up -d --wait
upgrade:
	$(MAKE) ci
	$(MAKE) deploy

backup:
	$(UV) run --frozen python scripts/backup.py backup
restore-drill:
	$(UV) run --frozen python scripts/pitr_drill.py
logical-restore-drill:
	$(UV) run --frozen python scripts/backup.py restore-drill
