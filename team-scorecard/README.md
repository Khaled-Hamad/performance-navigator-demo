# Team ScoreCard

A private workforce and performance tracker built with Django 5.2 LTS, PostgreSQL
16+, Procrastinate, server-rendered templates, HTMX, Alpine CSP and ECharts.
There is no JavaScript build chain, Redis, proprietary cloud service or ticketing
integration. Customer personal information must never be entered.

**Release status: not production-ready.** The current source passes the
200-engineer local benchmark, including My Day and uncached Team Overview.
See [GO-LIVE](docs/GO-LIVE.md) for exact source-bound evidence and outstanding
production release gates.
SPEC.md and AGENTS.md are the implementation contract.

This repository contains source, tests, and operator documentation, not a running
service. Evidence referenced under `artifacts/` is generated locally and is not
included in Git. Building and running the app does not require GitHub.

## Workspace design

Team ScoreCard implements the Performance Navigator visual design in its
authenticated workspace. It does not embed the browser-only prototype.
Django renders screens and handles scoped reads and form submissions; HTMX
refreshes parts of those screens over the same origin. PostgreSQL remains the
source of record, and the web app and Procrastinate jobs use the same rules
engine for calendar, staffing and scores. The redesign needs no new service,
dependency or database migration.

Desktop users can minimize the sidebar; mobile users get role-specific shortcuts
and the complete navigation under **More**. My Day and Team Today surface live
work and review queues. Schedule grids use labelled **O** (onsite), **R**
(remote), and red **NA** (not scheduled) badges alongside distinct leave and
holiday labels. **My growth** shows only your explicitly shared coaching notes.

## Local development

Use Python 3.12+, `uv` and an actual, disposable PostgreSQL 16+ database. Do not
substitute SQLite. Supply `DJANGO_SECRET_KEY` and `DATABASE_URL` through the
environment. For passwordless libpq lookup, set `PGPASSFILE` outside this folder.
Optional local SMTP is Mailpit, never an invented company SMTP account.

```sh
uv sync --frozen --all-groups
uv run python manage.py tsc_bootstrap --admin-email you@yourcompany.example --sample-data
uv run python scripts/vendor.py --verify
uv run python manage.py collectstatic --noinput
```

Run the ASGI service behind local HTTPS; secure cookies and HTTPS redirects stay
enabled in development. Run the worker separately:

```sh
uv run uvicorn teamscorecard.core.asgi:application --host 127.0.0.1 --port 8000 --no-access-log
uv run python manage.py procrastinate worker
```

The web port must be reachable **only** by the trusted reverse proxy. Use Caddy
for HTTPS. Accept the single-use invitation printed once by bootstrap, enrol
MFA, and configure team reviewers. Ops requires two independent primary factors.
`--sample-accounts` invites fictional example.com accounts; never use production
SMTP to send these. `--me-as-engineer` additionally provisions a pilot Technical
Advisor profile and team reviewer links; it is forbidden in production.

## Deployment and verification

Copy `.env.example` to a mode-0600 orchestration `.env` and
`.env.runtime.example` to a separate restricted `APP_ENV_FILE`. Never expose
owner/admin credentials to web/worker. Supply real configuration, independent
encrypted S3 repositories (or explicitly selected off-host POSIX mounts) and immutable app/database/proxy image digests, then follow
[OPERATIONS](docs/OPERATIONS.md). Empty secrets are
not usable defaults. Linux/container validation is independent of host-local
Windows validation tooling.

`make build` supports declared Debian and Alpine Python bases. The separate
`make build-database-alpine` target builds vendored, checksum-verified pgBackRest
2.60.0 in an isolated builder while preserving the Debian package recipe.
Actual Linux image/runtime checks do not imply a full Compose deployment,
physical restore or production readiness. The examined public Caddy base still
fails its advisory gate; no image findings are waived.

```sh
make ci
make deploy
make bootstrap ARGS="--admin-email you@yourcompany.example"
uv run python manage.py tsc_check
```

`make dev` uses the same secure composition plus the development overlay:
Uvicorn reloads source and the worker mounts current source (restart the worker
after task changes). `make sample-data`, `make remove-sample-data` and
`make verify-vendor` expose the prescribed management commands. `make upgrade`
requires successful CI before deployment; the migration container performs
idempotent `tsc_bootstrap --update` before web/worker startup.
Make defaults to `deploy/compose.s3.yaml`; select off-host mounts with
`BACKUP_COMPOSE_FILE=deploy/compose.posix.yaml`. Direct Compose commands must
explicitly include the base file and selected storage overlay.
Compose **2.24.4+** is required for the isolated S3 restore overlay.
`make restore-drill` verifies physical WAL/PITR; the separately named
`make logical-restore-drill` cannot satisfy physical readiness.

`make ci` intentionally fails when required tools, coverage, security findings or
acceptance evidence are missing. It must not be bypassed to claim readiness.
Real Firefox E2E requires `FIREFOX_BINARY` and `GECKODRIVER_BINARY`; profiles are
temporary, and Selenium Manager downloads are not used. Browser acceptance
collects current static assets and includes light/dark, actual 360 px, keyboard
and rendered contrast checks; it is not manual WCAG or live-device certification.
The current development-host run passed **571 non-load tests** without skips
or warnings. Combined coverage is **95.36%**, with 100% statement and branch
coverage for rules/repository and the required service thresholds met. The
source-bound inventory records 89 recursive URL leaves, 22 resources, 20,491
permission/CSRF checks and 168 job/calendar checks. The rebuilt Linux app image
scan found no High/Critical findings. A fresh scan of the preserved backup
image found an updated libxml2 advisory; the unchanged signed-Alpine recipe
produced a rebuilt backup archive with zero High/Critical findings. Local evidence
does not replace a full deployment, independent physical PITR, live-provider
checks or independent acceptance.

Read [SECURITY](docs/SECURITY.md), [PRIVACY](docs/PRIVACY.md),
[ADMIN-GUIDE](docs/ADMIN-GUIDE.md), [MANAGER-GUIDE](docs/MANAGER-GUIDE.md),
[ENGINEER-GUIDE](docs/ENGINEER-GUIDE.md) and [DECISIONS](docs/DECISIONS.md).
