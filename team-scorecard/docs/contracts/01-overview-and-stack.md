# Team ScoreCard build spec — Scope, non-negotiables, stack and architecture (sections 1–3)

> Part of the Team ScoreCard full-stack build spec v1.0 (30 Oct 2026). Section numbers match `assets/SPEC.md`. Non-negotiables (section 1.2) and security (section 13) override everything.

## 1. Mission, scope and non-negotiables

### 1.1 What the application does

Team ScoreCard is a team-performance and workforce tracker for support engineering teams (seeded for Exchange support teams in Cairo and Dublin, but nothing is hard-coded to them).

| Audience | What they do |
|---|---|
| **Engineers** | Log their day in under two minutes (case counters + hours by category), fix and resubmit returned days, see *My scorecard*, request leave, see the team schedule, rate their skills, track certifications and promotion evidence (*My growth*), and optionally talk to the ScoreCard Assistant. |
| **Team leads, managers, technical advisors** | Review, approve or return daily logs; decide leave with its staffing impact; plan and publish schedules; validate skills; keep coaching notes; enter quality scores; prepare promotion panel packs; receive digests and private alerts. |
| **Ops admins / WFM** | Configure teams, calendars, categories, skills, KPI targets, the career ladder, users and roles, channels and jobs; import data; follow the go-live readiness page and system health. |
| **Leadership** | Read-only analytics across all teams. |

### 1.2 Non-negotiables (MUST)

1. **No Microsoft dependency.** Building, running and operating the system MUST NOT require any Microsoft product, service, account or licence. Excluded explicitly: Power Platform (Power Apps, Power Automate, Dataverse, Copilot Studio, Power BI), Microsoft 365 (Outlook / Exchange Online, Teams, SharePoint, OneDrive, Graph), Entra ID / Azure AD, every Azure service, SQL Server, .NET, TypeScript, GitHub and GitHub Actions, Playwright, VS Code-specific project files, Windows-only tooling, Windows time-zone IDs, and Segoe UI or other Microsoft fonts. The operator MAY later plug in any standards-based OpenID Connect identity provider, but the app MUST work fully without one.
2. **Internet-facing and secure by default.** HTTPS only, invite-only accounts, multi-factor authentication for every account, least privilege everywhere, OWASP ASVS 4.0.3 Level 2 as the target (section 13).
3. **One rules engine.** Calendar, due-day, KPI, target and status logic exists once (section 6) and gives identical numbers on every surface: My scorecard, the weekly snapshot, the digest, the alerts, analytics and the assistant. Golden tests prove it (section 17).
4. **Privacy by design.** Engineers see only their own performance data. Colleagues' leave reasons show as **Away**. Coaching notes are for managers unless shared. Manager alerts are private. No customer personal data: case numbers only. Every manager-facing email ends with: *"Use these numbers to start supportive conversations – never as the only basis for performance decisions."*
5. **Configurable without code.** Every default in section 20 is a setting or reference data that an Ops Admin can change in the console.
6. **Full parity.** Every row of the traceability tables in section 19 is delivered and has a test.
7. **No frontend build toolchain.** No Node.js and no npm. Front-end libraries are vendored, pinned files.

### 1.3 What replaces what

| v1.1 (Power Platform) | This application |
|---|---|
| Dataverse tables, choices, alternate keys, auditing | PostgreSQL tables, enumerations, unique constraints, trigger-based audit history |
| Security roles (Basic / Local / Global depth), row ownership, F11 owner hand-over | Application roles + scoped queries; access follows the engineer link, so F11 is no longer needed |
| Entra ID sign-in | App accounts with passkeys or TOTP; optional generic OIDC single sign-on |
| Canvas app **My Day** + StartScreen deep links | `/my` responsive web app, installable as a PWA, with real URLs for every screen |
| Model-driven **Team Ops Console**, views, forms, dashboard, custom pages | `/console` with the same views, forms, rules and pages (Team Calendar, Skill Matrix, Promotion Readiness) |
| Power Automate flows F1–F10, connection references, environment variables | Background worker jobs F1–F10 with per-team time zones, settings pages, run history and failure alerts |
| Teams adaptive cards / Flow bot | Web push notifications + in-app notification centre; optional chat adapter (Mattermost or Slack direct messages) |
| Outlook connector emails | SMTP through any mail provider |
| Approvals connector | Built-in approvals with notifications and a 14-day expiry |
| Power BI P1–P8, row-level security, scheduled refresh, Engineer 360 embed | `/analytics` pages on live data with the same access scoping, and an Analytics tab on Engineer 360 |
| Copilot Studio agent (O4) | Optional built-in assistant that talks to any OpenAI-compatible LLM endpoint the operator chooses; drafts only |
| *Install All.js* and setup scripts | `make bootstrap` (migrations + reference data + optional sample data + first admin invite), idempotent |
| Windows time-zone IDs | IANA time-zone IDs (`Africa/Cairo`, `Europe/Dublin`) |
| Column security on validated skill levels | Field-level rules in the policy layer, enforced on the server |

---

## 2. Technology stack (decided)

Choose the latest stable release of each item when you start, pin it, and record the versions in `docs/DECISIONS.md`.

| Layer | Choice | Why / how |
|---|---|---|
| Language | **Python 3.12+** | One language for web, jobs and rules |
| Web framework | **Django** (5.2 LTS or newer) | Mature security defaults: CSRF, auto-escaping, ORM, migrations, password hashing, clickjacking protection |
| Database | **PostgreSQL 16+** | Constraints, arrays, JSONB, triggers, row locks; never exposed to the internet |
| UI | **Django templates + HTMX + Alpine.js (CSP build) + Apache ECharts**; hand-written CSS with design tokens (Appendix C) | Server-rendered, fast, no build step. Vendored files in `static/vendor/` with SHA-256 checksums |
| Accounts & MFA | **django-allauth** (accounts, MFA: WebAuthn passkeys, TOTP, recovery codes; optional generic OpenID Connect) | Invite-only, rate-limited, re-authentication for sensitive actions |
| API | **Django Ninja** under `/api/v1` (OpenAPI) | Imports (quality scores), assistant tools, health; personal access tokens |
| Background jobs | **Procrastinate** (PostgreSQL-backed queue with periodic tasks) | No extra broker; one `worker` container |
| Audit history | **django-pghistory** (PostgreSQL triggers) | Who changed what, old and new values, also for bulk updates |
| Email | Django SMTP backend, HTML + plain-text templates | Any provider (self-hosted relay, Amazon SES, Mailgun, Postmark, Brevo…) |
| Push | **pywebpush** (VAPID) + service worker | Replaces Teams cards |
| HTTP client | **httpx** with timeouts | Chat adapter, LLM endpoint |
| Static files | **WhiteNoise** with hashed file names | No CDN at runtime |
| Reverse proxy / TLS | **Caddy 2** | Automatic HTTPS (Let's Encrypt or ZeroSSL), HTTP/2 and HTTP/3, compression |
| Packaging | OCI images, **Docker Compose** (Podman works too) | One `compose.yaml` for production, one for development |
| Dependency management | **uv** with a lock file containing hashes | Reproducible builds |
| Logging | JSON logs (python-json-logger) with request IDs | No secrets or personal data in logs |
| Error tracking (optional) | Sentry-compatible SDK pointed at a self-hosted **GlitchTip** | Off unless configured |
| Backups | **pgBackRest** or **WAL-G** to S3-compatible storage, encrypted | Point-in-time recovery |
| Tests | pytest, pytest-django, factory_boy, time-machine, hypothesis, **Selenium** with headless Firefox, OWASP ZAP baseline | No Playwright |
| Quality gates | ruff, mypy (django-stubs), bandit, pip-audit, semgrep, gitleaks, Trivy | All run by `make ci` |
| CI | A `Makefile` pipeline that runs on GitLab CI, Forgejo/Codeberg Actions, Woodpecker or a plain server | Not tied to any CI vendor |

**Dependency rules.**
- Allowed licences: MIT, BSD, Apache-2.0, PSF, ISC, MPL-2.0, LGPL (dynamic use), OFL for fonts. List every third-party component in `docs/THIRD-PARTY.md`.
- Vendored JavaScript (HTMX, Alpine.js CSP build, ECharts) lives in `static/vendor/` with versions and SHA-256 sums in `static/vendor/CHECKSUMS`; `make verify-vendor` fails on any mismatch.
- Use system fonts (`system-ui, -apple-system, "Noto Sans", "Liberation Sans", sans-serif`). If a brand font is wanted later, self-host an OFL font such as Inter.
- Call the LLM endpoint and chat services with plain HTTP (httpx), not vendor SDKs.

---

## 3. Architecture

```text
Internet ──443──► Caddy (TLS, HSTS, compression, body-size limit)
                    │ internal network only
                    ▼
                 web  (Django, ASGI, uvicorn workers) ───────► PostgreSQL (no public port)
                                                        ▲
                 worker (Procrastinate: queued jobs + 5-minute scheduler tick) ─┘
                    ├──► SMTP relay ............ email
                    ├──► Web Push services ..... browser notifications
                    ├──► Chat bot API .......... optional (Mattermost / Slack)
                    └──► LLM endpoint .......... optional (OpenAI-compatible API)
                 backup (pgBackRest / WAL-G) ──► S3-compatible object storage, encrypted
```

**Django apps (one folder each under `src/teamscorecard/`):**

| App | Responsibility |
|---|---|
| `core` | Settings, design-system templates and components, security middleware (CSP nonce, request ID), time-zone helpers, settings store |
| `accounts` | Custom user (email login), invitations, roles, MFA policy, sessions, personal access tokens, security events |
| `org` | Support teams, engineers, job roles, shift templates, workloads, skill areas, work categories, public holidays, skills, KPI targets |
| `rules` | **The rules engine** (section 6): pure functions, no ORM imports; plus `rules/repository.py`, the only place that loads data for it |
| `daylog` | Daily logs and time entries, submit and review services |
| `schedule` | Schedule days, leave requests, approvals, staffing |
| `skills` | Skill ratings, matrix, coverage |
| `scorecards` | Weekly scorecards, quality scores, coaching notes |
| `career` | Certifications, promotion evidence, ladder requirements, readiness, panel packs |
| `notify` | Channels (in-app, push, email, chat), templates, reminder log, notification centre |
| `jobs` | Scheduler tick, jobs F1–F10, housekeeping, run history, failure alerts |
| `analytics` | P1–P8 and O3 pages, metric queries, CSV export |
| `myday` | Engineer screens (`/my`) |
| `console` | Manager, WFM and admin screens (`/console`), go-live readiness page |
| `assistant` | Optional ScoreCard Assistant |
| `api` | Django Ninja routers |
| `setup` | `bootstrap`, reference data, sample data, import/export commands |

**Layering.** Views are thin. They call **services** (use cases, transactions, authorization checks, audit) which call the **rules engine** (pure) and **repositories** (queries). Templates never compute KPIs.

**Time.** Store instants as UTC `timestamptz` and business dates as `date`. "Today" is always computed in the engineer's team time zone. Show times in the viewer's team time zone with a zone label. Use `zoneinfo`; handle daylight-saving gaps and overlaps (Africa/Cairo and Europe/Dublin both have them).

**Concurrency.** Daily logs, schedule days, leave requests and skill ratings carry a `version` integer for optimistic locking (a stale save gets "This day changed since you opened it – reload"). Approvals and decisions use `SELECT … FOR UPDATE` so a request can never be decided twice.

**Routes.**

```text
/                      role-based landing: /my (has engineer row) · /console (reviewer/ops) · /analytics (leadership)
/accounts/…            sign-in, MFA, passkeys, password reset, invitation acceptance
/my                    My day (home)                     /my/log?date=YYYY-MM-DD   Log my day
/my/scorecard          My scorecard                      /my/leave                 My schedule & leave
/my/skills             My skills                         /my/growth                My growth (O1)
/team/schedule         Team schedule (read view of M6)   /skills/matrix            Skill matrix (M8, also linked from My Day)
/review                Review queue (logs + leave), shared by My Day and the console
/console               Team Today (M1)                   /console/logs[/<id>]      M2, M3
/console/engineers/<id>?tab=…  Engineer 360 (M4)         /console/schedule         M5   /console/calendar  M6
/console/leave[/<id>]  M7                                /console/skills           M8 lists
/console/scorecards, /console/quality-scores, /console/coaching            M9
/console/promotion     Promotion Readiness (O2)          /console/config/…         M10
/console/admin/{users,settings,channels,jobs,audit,imports,readiness}
/analytics/{overview,engineer/<id>,time,cases,schedule,skills,data-quality,engineer-360,certifications}
/notifications         notification centre               /assistant                optional
/api/v1/…              API (OpenAPI docs visible to Ops Admin only)
/healthz  /readyz      health (no data)                  /manifest.webmanifest  /sw.js
```

Every notification link is a plain deep link (for example `https://<APP_DOMAIN>/my/log?date=2026-11-01`). After sign-in the user lands on it. Links never carry tokens.
