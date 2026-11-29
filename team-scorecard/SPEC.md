# Team ScoreCard — Full-Stack Build Spec

**Self-hosted · reachable from the internet · secure by default · no Power Platform and no Microsoft products**

Version 1.0 · 30 October 2026

Built from *Team ScoreCard - Go-Live Checklist.md* (v1.1) and the Team ScoreCard v1.1 design guides: Dataverse setup, My Day app, Team Ops Console, custom pages, flows F1–F11, Power BI P1–P8, career add-on O1–O3 and the ScoreCard Assistant (O4). Every task in the checklist is mapped to a feature of this application in section 19.

---

## 0. How to use this file

| You use… | Do this |
|---|---|
| **A prompt** | Open your AI coding agent in an empty folder. Attach or paste this file, then paste the kickoff prompt below. |
| **A repo spec** | Save this file as `SPEC.md` in an empty repository. Put the kickoff prompt in `AGENTS.md`, which most coding agents read automatically. |
| **A skill** | Copy the `team-scorecard-fullstack` skill folder (delivered with this file) into your agent's skills folder. It holds the same content, split into references. |

### Kickoff prompt (copy as is)

```text
You are the lead engineer for "Team ScoreCard". Build the complete application described in SPEC.md, one phase at a time, following the build plan in section 18.

Rules:
1. Section 1 (non-negotiables) and section 13 (security) override everything else. Never weaken a security control, skip or disable a test, or add a Microsoft product or service to make something work.
2. Use only the stack in section 2. Any new dependency needs a one-line justification in docs/DECISIONS.md.
3. Calendar, due-day, KPI, target, status, staffing, skills-coverage and readiness logic lives only in the rules engine (section 6). Screens, jobs, analytics and the assistant call it.
4. For each phase: restate its scope and exit criteria; write the tests first for rules and permissions; implement; run `make ci` until it passes; update the docs; then report what was built, the test results and any open questions. Continue with the next phase unless I say stop.
5. When the spec is silent or ambiguous, choose the most privacy-preserving, least-privilege option, record it in docs/DECISIONS.md and continue. Ask me only when a choice is irreversible or changes scope.
6. Never invent real people, customers or credentials. Sample data is fictional and uses example.com.

Start with Phase 0.
```

**Words used in this spec.** MUST / MUST NOT / SHOULD / MAY follow RFC 2119. "Final" day = a daily log that is Submitted or Approved. "Reviewer" = a user who can review a team (section 4.2). "Team time" = the team's IANA time zone. Wireframe IDs (M1–M10, P1–P8, N1–N8, O1–O4) and flow IDs (F1–F11) are kept from v1.1 so you can trace every feature.

---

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

---

## 4. Roles, access and privacy

### 4.1 Application roles

A user can hold several roles. Roles are assigned when an Ops Admin invites a user and can be changed later (re-authentication required, change audited).

| Role | Who | v1.1 equivalent |
|---|---|---|
| **Engineer** | Everyone who logs their day, including leads who log their own day | TSC Engineer |
| **Team Manager** | Team leads, managers and technical advisors who review logs, decide leave, plan schedules and validate skills | TSC Team Manager |
| **Ops Admin** | WFM, technical advisors running the tool, app administrators | TSC Ops Admin |
| **Leadership Viewer** | Read-only leaders | TSC Leadership Viewer |
| *Superuser* | Break-glass account only; not used day to day | System Administrator |

### 4.2 Scopes

- **Me** – the engineer row linked to the signed-in user (`engineer.user_id = user.id`).
- **Managed teams** of a user with the Team Manager role – active teams where `team.manager = user` **or** `team.technical_advisor = user` **or** (the user's own engineer row has a job role flagged *is lead* – Team Lead, Manager, Technical Advisor – **and** the team is that engineer's team). A user without the Team Manager role has no managed teams, whatever the team rows say.
- **Reviewer** – a user with at least one managed team. Ops Admins can review every team.
- **All** – every team (Ops Admin, Leadership Viewer).

### 4.3 Permission matrix

C = create, R = read, U = update, D = delete, A = approve / decide / validate. "Team" = engineers of the user's managed teams.

| Resource | Engineer | Team Manager | Ops Admin | Leadership Viewer |
|---|---|---|---|---|
| Reference data (teams, categories, skills, holidays, KPI targets, ladder, job roles, shifts, workloads, skill areas) | R | R | CRUD | R |
| Engineer directory (name, team, job role, work mode, primary queue) | R | R | CRUD | R |
| Engineer details (email, capacity override, start / left dates, career level, depth area, user link) | own R | team R; U career level and depth area | CRUD | R |
| Daily logs and time entries | own C R U, within the back-fill window, never once Approved; D only own Drafts | team R U; A (approve, return, reopen) | CRUD + A | R |
| Schedule days | R all; others' leave reasons masked as **Away** | team C R U D; publish week | CRUD | R (reasons masked) |
| Leave requests | own C R; cancel own *Requested* | team R; A (approve, reject); cancel approved | CRUD + A | R (reasons masked) |
| Skill ratings | own: U self level and *wants to grow*; R validated and target | team: U validated, target, evidence, development action (A) | CRUD + A | R |
| Weekly scorecards | own R; U *acknowledged* | team R; U manager comment | CRUD; recompute | R |
| Quality scores | own R | team C R U D; CSV import | CRUD; CSV import | R |
| Coaching notes | own R **only when shared** | team C R U D | CRUD | – |
| Certifications | own C R U (no D) | team R U | CRUD | R |
| Promotion evidence | own C R U (no D; cannot set Accepted / Not accepted; cannot add *Panel defence*) | team R; A (accept / not accept) | CRUD + A | R |
| Reminder log | – | team R | R | R |
| Analytics | own Engineer Scorecard (P2) and Engineer 360 (P8) only | managed teams, all pages | all | all |
| Users, roles, settings, channels, jobs, audit log, imports, readiness | – | – | CRUD (re-authentication) | – |
| Assistant | own data only | own data only | own data only | own data only |

### 4.4 Hard rules

1. **No self-review, for anyone, Ops Admin included:** approving or returning your own daily log, deciding your own leave, validating your own skill levels and accepting your own evidence are refused (HTTP 403 and a clear message).
2. **Leave reasons.** The leave type and the availability values *Annual leave*, *Sick leave* and *Comp off* are visible only to the engineer, the reviewers of the engineer's team and Ops Admins. Everyone else sees **Away**. Queries that serve "who is away" MUST NOT select the reason column.
3. **Engineers cannot** change their own team, job role, career level, validated or target skill levels, evidence status, or any approved day; they cannot edit days older than the back-fill window (default 7 days).
4. **Private alerts (N8)** go to the team's manager only (technical advisor when no manager is set) and are never copied to anyone else.
5. **Coaching notes** are visible to the engineer only after a reviewer ticks *Shared with engineer*. Leadership never sees them.
6. **Exports** (CSV) respect the same scopes and are recorded as security events.
7. **Hidden is not protected.** Templates hide actions a user can't take, but every view, HTMX partial and API endpoint enforces the rule on the server.

### 4.5 How to enforce it

- A single policy module `accounts/policy.py`: `can(user, action, obj_or_class) -> bool` and `require(...)`.
- Every model with personal data gets a manager method `visible_to(user)` that applies the scope; views, HTMX partials, analytics queries, exports, jobs that act for a user, and the assistant all go through it.
- Primary keys are UUIDs, but never rely on that: an unknown or out-of-scope ID returns 404.
- The permission test suite (section 17) discovers every URL pattern and checks every role against own, same-team and other-team objects.
- Optional defence in depth (Phase 9): PostgreSQL row-level security policies keyed on a per-request `SET LOCAL app.user_id`.

---

## 5. Data model

PostgreSQL, Django models, snake_case names. Unless stated otherwise every table has `id uuid primary key`, `created_at`, `updated_at` (`timestamptz`), `created_by`, `updated_by` (FK user, null for system jobs). Tables marked **[audited]** keep full change history (django-pghistory). Tables marked **[version]** have an optimistic-lock `version int`. Reference tables have `is_active bool default true`; deactivate instead of delete when rows are referenced.

### 5.1 Enumerations (stored as short text keys, shown with these labels)

```text
daily_log_status   draft "Draft" · submitted "Submitted" · returned "Returned for correction" · approved "Approved"
work_week          sun_thu "Sunday–Thursday" · mon_fri "Monday–Friday" · custom "Custom"
work_mode          office · hybrid · remote
severity           sev_a "Sev A" · sev_b "Sev B" · sev_c "Sev C"
category_group     case_work "Productive – Case work" · non_case "Productive – Non-case" · enablement "Enablement"
                   · shrinkage "Shrinkage" · leave "Leave"
availability       office "Working – Office" · remote "Working – Remote" · on_call "On-call" · training "Training (full day)"
                   · annual_leave "Annual leave" · sick_leave "Sick leave" · public_holiday "Public holiday"
                   · comp_off "Comp off" · off "Weekend / Off"
                   working  = office, remote, on_call, training
                   available for cases = office, remote, on_call
                   private (shown as "Away" to others) = annual_leave, sick_leave, comp_off
schedule_source    manual · leave_approval · holiday_calendar · bulk_import · external_sync
leave_type         annual · sick · casual "Casual / emergency" · comp_off "Comp off" · training "Training / conference" · other
leave_status       requested · approved · rejected · cancelled
approval_state     pending · expired · decided
kpi                utilization "Utilization %" · cases_resolved "Cases resolved per week" · open_backlog "Open backlog"
                   · compliance "Logging compliance %" · training_hours "Training hours per month"
                   · escalation_rate "Escalation rate %" · csat "CSAT %" · quality_audit "Quality audit score %"
                   · fcr "First contact resolution %" · aht "Average handle time (h)" · mentorship_hours "Mentorship hours per month"
kpi_scope          team · role · engineer
direction          higher_is_better · lower_is_better
kpi_status         on_track "On track" · watch "Watch" · needs_support "Needs support"
reminder_channel   push "Push" · email "Email" · push_email "Push + Email" · chat "Chat" · chat_email "Chat + Email"
reminder_type      daily · catch_up · weekly · escalation · skills_review · schedule · leave_decision
reminder_result    sent · failed
coaching_type      one_on_one "1:1" · coaching · recognition · feedback · development_plan "Development plan"
career_level       l1 "L1 – Associate Support Engineer" · l2 "L2 – Support Engineer" · l3 "L3 – Senior / Principal Engineer"
cert_tier          fundamentals · associate · expert · specialty · other
cert_status        planned · in_progress · earned · expired
evidence_type      certification · kpi_record "KPI record" · case_study · mentoring · knowledge_article · panel_defence · other
evidence_status    planned · in_progress · submitted · accepted · not_accepted
```

### 5.2 Reference tables (editable in the console, seeded in section 16)

```text
job_role            name (unique), is_lead bool, sort_order
                    seed: Associate Support Engineer, Support Engineer, Senior Support Engineer, Escalation Engineer,
                          Principal Engineer, Technical Advisor (lead), Team Lead (lead), Manager (lead)
shift_template      name (unique), start time null, end time null, hours numeric(4,2), sort_order
                    seed: Morning 07:00–15:00 · Day 09:00–17:00 · Evening 14:00–22:00 · Night 22:00–06:00 · Flexible
                          · Weekend on-call · Off
workload            name (unique), sort_order        seed: the 6 workloads in section 16
skill_area          name (unique), sort_order        seed: the 8 skill areas in section 16
cert_track          name (unique), sort_order        seed: Azure, Microsoft 365, Security, Power Platform, Dynamics 365,
                                                           Networking, Other   (domain data only, editable)

support_team        name unique · office text (matches public_holiday.office, case-insensitive, trimmed)
                    · time_zone text (IANA, validated with zoneinfo) · work_week enum
                    · working_days smallint[] (0 = Sunday … 6 = Saturday; used when work_week = custom; empty → Sun–Thu)
                    · standard_hours numeric(4,2) default 8 (0–24) · reminder_time time default 15:30 (team time)
                    · escalation_days int default 2 (0–30) · reminder_channel enum default push_email
                    · min_staffing int default 3 · manager FK user null · technical_advisor FK user null
work_category       name unique · group enum · is_productive bool (counts toward utilization)
                    · is_available bool (false for leave / holiday) · requires_case bool
                    · counts_as_training bool · counts_as_mentorship bool · counts_as_escalation bool
                    · sort_order int · colour char(7) hex
public_holiday      name · date · office · half_day bool                       unique (office, date, name)
skill               name unique · area FK skill_area · description · is_critical bool
                    · min_coverage int null (blank = 2: engineers at validated level ≥ coverage level)
kpi_target          name · kpi enum · scope enum · team FK null · job_role FK null · engineer FK null
                    · target, amber, red numeric(10,2) · direction enum · effective_from date null · effective_to date null
                    CHECK: scope=team → team set, others null; scope=role → job_role set; scope=engineer → engineer set
ladder_requirement  name · level enum career_level · evidence_type enum · mandatory bool · sort_order
                    · description · accepted_exam_codes text[] (upper-case, e.g. {AZ-104,MS-102})
```

### 5.3 People and work

```text
engineer [audited]  full_name · email citext unique (must equal the sign-in address) · alias
                    · user FK user unique null · team FK support_team (required) · job_role FK · default_shift FK shift_template
                    · work_mode enum · primary_queue FK workload · start_date · left_on date null (NEW: last working day)
                    · capacity_hours numeric(4,2) null (override, e.g. part-time) · career_level enum null
                    · depth_area FK skill_area null (T-shape) · is_active
daily_log [audited][version]
                    engineer FK · log_date date · status enum default draft · planned_hours numeric(4,2)
                    · new_cases, cases_worked, cases_resolved, fcr_cases, backlog, escalations, collaborations int ≥ 0
                    · total_hours, productive_hours numeric(4,2) · utilization_pct numeric(5,1)
                    · highlights text (≤ 2000) · blockers text (≤ 2000) · submitted_at timestamptz
                    · reviewed_by FK user null · reviewed_at timestamptz · review_comment text (≤ 400)
                    UNIQUE (engineer, log_date) · CHECK fcr_cases ≤ cases_resolved · CHECK total_hours ≤ 24
                    (the 12 h warning and 16 h limit are settings enforced by validation, section 6.11)
time_entry [audited]
                    entry_no text unique ("TE-000001", from a sequence) · daily_log FK (cascade delete)
                    · engineer FK (denormalised, must equal daily_log.engineer) · entry_date (= daily_log.log_date)
                    · category FK work_category · hours numeric(4,2) 0.25–16 in 0.25 steps
                    · case_number text null (≤ 30, must match setting CASE_NUMBER_PATTERN, default ^[A-Za-z0-9-]{6,30}$)
                    · severity enum null · workload FK null · notes text null (≤ 400, no personal data)
schedule_day [version]
                    engineer FK · date · shift FK shift_template null · start_at, end_at timestamptz null
                    · planned_hours numeric(4,2) · availability enum · is_working bool (derived from availability on save)
                    · source enum · leave_request FK null (set when source = leave_approval) · notes text (≤ 400)
                    UNIQUE (engineer, date)
leave_request [version]
                    engineer FK · leave_type enum · start_date · end_date · working_days int
                    · status enum default requested · approver FK user null · decided_at · decision_comment (≤ 400)
                    · approval_state enum default pending · approval_expires_at timestamptz · cancelled_at
                    CHECK end_date ≥ start_date
skill_rating [audited][version]
                    engineer FK · skill FK · self_level smallint 0–4 null · validated_level 0–4 null · target_level 0–4 null
                    · wants_to_grow bool · assessed_on date · validated_by FK user null · validated_on date
                    · evidence text (≤ 400) · development_action text (≤ 400)
                    UNIQUE (engineer, skill)
```

### 5.4 Scorecards, quality and coaching

```text
weekly_scorecard    engineer FK · week_start · week_end · days_scheduled · days_logged · compliance_pct
                    · capacity_hours · logged_hours · productive_hours · utilization_pct · case_work_hours
                    · training_hours · mentorship_hours · new_cases · cases_resolved · fcr_cases · backlog_end
                    · escalations · escalation_rate_pct · fcr_pct · aht_hours · csat_pct · quality_audit_pct
                    · overall_status enum null · kpi_detail jsonb (per KPI: value, target, amber, red, direction,
                      pro-rate factor, status) · manager_comment (≤ 400) · acknowledged bool · acknowledged_at
                    · engine_version text · computed_at
                    UNIQUE (engineer, week_start)
quality_score [audited]
                    engineer FK · month date (first day of month) · csat_pct numeric(4,1) null (0–100) · csat_responses int null
                    · quality_audit_pct numeric(4,1) null (0–100) · audits int null · source text (e.g. "Survey import", "Manual")
                    · notes (≤ 400)                                  UNIQUE (engineer, month)
coaching_note [audited]
                    engineer FK · author FK user · date · title · type enum · summary text · agreed_actions text
                    · follow_up_date null · shared_with_engineer bool default false
```

### 5.5 Career add-on

```text
certification [audited]
                    engineer FK · exam_code text (upper-case) · title · tier enum · track FK cert_track · status enum default planned
                    · earned_on null · renewal_due null (blank = does not expire) · partner_skilling bool · exam_retiring bool
                    · credential_url text null (https only)          UNIQUE (engineer, exam_code)
promotion_evidence [audited][version]
                    engineer FK · requirement FK ladder_requirement null · target_level enum · evidence_type enum
                    · status enum default planned · cycle text ("2026-H2", pattern ^\d{4}-H[12]$) · description (≤ 2000)
                    · link text null (https only) · reviewed_by FK user null · reviewed_on date null
```

### 5.6 Platform tables

```text
user                email citext unique (login) · display_name · is_active · time_zone override null · locale · last_login
                    roles via Django groups: engineer, team_manager, ops_admin, leadership_viewer
invitation          email · roles text[] · invited_by · token_hash (SHA-256) · expires_at (72 h) · accepted_at · revoked_at
notification        user FK · kind · title · body · link (relative path) · created_at · read_at
push_subscription   user FK · endpoint (unique) · p256dh · auth · user_agent · created_at · last_success_at · failures int
chat_identity       user FK · provider · external_user_id · verified_at            (optional chat adapter)
reminder_log        engineer FK · date · reminder_type enum · channel enum (channel actually used) · sent_at · result enum · detail
app_setting         key unique · value jsonb · updated_by · updated_at          (defaults in section 20)
job_setting         job_code unique (F1…F10, housekeeping) · enabled bool · params jsonb
job_run             job_code · team FK null · run_date (team-local date) · slot text · status (queued/running/succeeded/failed/skipped)
                    · started_at · finished_at · summary jsonb · error_id · error_text
                    UNIQUE NULLS NOT DISTINCT (job_code, team, run_date, slot)   ← makes every scheduled run idempotent
api_token           user FK · name · token_hash · scopes text[] · expires_at (≤ 90 days) · last_used_at · revoked_at
security_event      user FK null · event · ip · user_agent · at · detail jsonb   (append-only)
import_batch        kind · file_name · rows_ok · rows_failed · errors jsonb · by · at
defaults_confirmation  key · confirmed_by · confirmed_at · value_snapshot jsonb
assistant_action    user FK · action (preview / save_draft / my_week / who_is_away / my_scorecard / my_readiness)
                    · at · outcome   (no message text)
```

### 5.7 Indexes (minimum)

`daily_log (engineer, log_date)`, `daily_log (status, log_date)`, `time_entry (daily_log)`, `time_entry (engineer, entry_date)`, `schedule_day (engineer, date)`, `schedule_day (date)`, `leave_request (engineer, status, start_date)`, `leave_request (status, approval_state)`, `skill_rating (skill)`, `weekly_scorecard (engineer, week_start)`, `quality_score (engineer, month)`, `reminder_log (date)`, `job_run (job_code, run_date)`, `notification (user, read_at)`.

---

## 6. Rules engine (one source of truth)

Package `src/teamscorecard/rules/`: pure, typed Python with no ORM imports, except `rules/repository.py`, which loads plain dataclasses for it. Bump `ENGINE_VERSION` on any rule change; weekly scorecards store it. My scorecard, Home tiles, the console, jobs F1–F10, analytics and the assistant MUST call these functions and nothing else.

### 6.1 Calendar

```text
team_days(team) → set of weekdays (0 = Sunday … 6 = Saturday)
    mon_fri                         → {1,2,3,4,5}
    custom with ≥ 1 working day     → exactly those days
    anything else (sun_thu, custom with none ticked, blank) → {0,1,2,3,4}
week_start(team, d)        Monday on or before d for mon_fri teams; Sunday on or before d for all others (custom too)
team_today(team)           current date in team.time_zone
is_full_holiday(team, d)   a public_holiday with office = team.office (trimmed, case-insensitive), date = d, half_day = false
is_team_working_day(team, d) = weekday(d) ∈ team_days(team) and not is_full_holiday(team, d)
first_working_day_of_week / last_working_day_of_week (team, d)  → first / last team working day of the team week, or none
team_working_days_in_month(team, year, month) = number of team working days in that month

is_employed(e, d)   (e.start_date blank or d ≥ start_date) and (e.left_on blank or d ≤ left_on)
is_working_day(e, d)
    not employed                → false
    schedule_day row exists     → row.is_working            (a schedule row always wins)
    otherwise                   → is_team_working_day(e.team, d)
planned_hours(e, d)
    not a working day           → 0
    row.planned_hours if set, else daily_log.planned_hours if set, else e.capacity_hours, else team.standard_hours, else 8
```

> **Harmonised rule.** In v1.1 full-day public holidays were skipped by reminders, leave counting and staffing, while My scorecard relied on schedule rows. This engine skips them everywhere, so a holiday is never a "missed" day on any screen. Engineers who changed team are evaluated with their current team (v1 simplification, record in DECISIONS.md).

### 6.2 Day facts

For an engineer and a date range the repository builds one `DayFact` per day; every KPI is a reduction over day facts.

```text
DayFact: engineer_id, date, is_working, planned_hours, log_status (or none), is_final, is_due,
         new_cases, cases_resolved, fcr_cases, backlog, escalations,
         hours_total, hours_productive, hours_case_work, hours_training, hours_mentorship, hours_by_category{}
is_final = log_status ∈ {submitted, approved}            (drafts and returned days count once resubmitted)
is_due   = is_working_day and (date < today  or  (date = today and is_final))      today = team_today
counts and hours are taken from final logs only; non-final days contribute zeros
```

### 6.3 KPIs for a period [start, end]

| KPI | Value | Blank when | Better | Target pro-rating |
|---|---|---|---|---|
| Utilization % | Σ productive hours ÷ Σ planned hours of due days × 100 | capacity = 0 | Higher | – |
| Cases resolved per week | Σ cases resolved | – | Higher | × (due days ÷ 5); no status without a due day |
| Open backlog | backlog of the latest final day in the period | no final day | Lower | – |
| Logging compliance % | due days with a final log ÷ due days × 100 | no due day | Higher | – |
| Training hours per month | Σ hours in categories with *counts as training* | – | Higher | × Σ over due days of 1 ÷ team working days in that day's month |
| Escalation rate % | Σ escalations ÷ Σ new cases × 100 | new cases = 0 | Lower | – |
| First contact resolution % | Σ resolved on first contact ÷ Σ resolved × 100 | resolved = 0 | Higher | – |
| Average handle time (h) | case-work hours (group *Productive – Case work*) ÷ Σ resolved | resolved = 0 | Lower | – |
| Mentorship hours per month | Σ hours in categories with *counts as mentorship* | no due day | Higher | same as training |
| CSAT % | `csat_pct` of the latest quality score with month between the 1st of (end month − 2) and end | no row or blank | Higher | – |
| Quality audit score % | `quality_audit_pct` of that same row | no row or blank | Higher | – |

- The first six are **core KPIs** and always show. The last five are **level KPIs** and show only when the engineer has a target for them (any scope). Every team is seeded with CSAT and quality-audit targets, so those two show for everyone.
- Hours on final logs dated in the period count even on non-working days (weekend work raises utilization); capacity only counts due days.
- On submit the daily log stores `total_hours`, `productive_hours` and `utilization_pct` = productive ÷ planned × 100, one decimal, **0 when planned = 0**.
- Display: percentages with one decimal, hours with up to two decimals, counts as integers. Compare at full precision.

> **Change from v1.1.** Training and mentorship hours use explicit category flags instead of "name contains training / mentor". The seed sets the flags on *Training & readiness* and *Mentoring & coaching*, so the numbers are the same.

### 6.4 Targets

```text
resolve_target(e, kpi, start, end):
    rows = active kpi_target rows for kpi whose effective dates overlap [start, end] (blank dates are open)
    first non-empty of: scope=engineer & engineer=e  →  scope=role & job_role=e.job_role  →  scope=team & team=e.team
    several rows in the winning scope (a target changed mid-period) → average target, amber and red;
    direction from the row with the latest effective_from
    then multiply target, amber and red by the KPI's pro-rate factor (6.3)
team views: average the team targets of the teams in view
```

### 6.5 Status and overall

```text
status(value, t):
    blank if value is blank, no target, or (log-based KPI – every KPI except CSAT and quality audit – and no due day)
    higher_is_better:  value < red → needs_support;  value < amber → watch;  else on_track
    lower_is_better:   value > red → needs_support;  value > amber → watch;  else on_track
overall = the worst status among the KPIs shown (needs_support > watch > on_track); blank if none
```

A value between the amber threshold and the target is **On track** (same as v1.1); tiles still show the target as the goal line.

### 6.6 Periods and weeks

- **Engineer week** (My scorecard, F5): the team week. Default view = last complete week. **Month** = calendar month, to date for the current month. You can't move into the future.
- **Analytics weeks** (multi-team pages): Sunday–Saturday, labelled by the Sunday ("Week of Sun 25 Oct"). Every supported work week fits inside one, so values equal the team-week values. Labels *This week*, *Last complete week*, *2 weeks ago*… move forward automatically.
- **Trends** always show the last 8 complete weeks (hours by category: 6) and ignore the week filter.

### 6.7 Team aggregation

Sum counts and hours. Utilization = Σ productive ÷ Σ capacity. Compliance = Σ due days logged ÷ Σ due days. FCR and handle time from the sums. Open backlog card = sum of each engineer's latest backlog (status is judged per engineer). CSAT and quality = average of each engineer's latest value.

### 6.8 Leave and staffing

```text
leave_working_days(e, start, end) = number of d in [start, end] with is_working_day(e, d)
leave_type → availability:  sick → sick_leave · comp_off → comp_off · training → training (stays a working day)
                            annual, casual, other → annual_leave
approve(request): for each working day: upsert schedule_day(availability = mapped value, is_working derived,
                  planned_hours = 0 – except training: capacity override, else team standard hours, else 8 –
                  source = leave_approval, leave_request = id)
cancel an approved request: delete its leave_approval rows; if a reviewer edited a row since, keep it and warn
available_for_cases(e, d) = employed and (row.availability ∈ {office, remote, on_call} if row else is_team_working_day)
staffing(team, d) = number of active engineers of the team available for cases
estimate(team, d) = no schedule_day rows exist for the team on d  → show "Estimate"
below_minimum(team, d) = is_team_working_day(team, d) and staffing < team.min_staffing
leave_impact(request) = per working day: staffing before, staffing after, minimum, below flag, who else is away
```

### 6.9 Skills

```text
coverage_level = setting (default 3)        minimum(skill) = skill.min_coverage or 2
proficient(skill, engineers) = engineers with validated_level ≥ coverage_level
below_minimum = proficient < minimum        single_point_of_failure = proficient = 1
next_in_line = validated_level = coverage_level − 1, wants_to_grow first, then self_level desc, then name
pending_validation = self_level set and (validated_on blank or assessed_on > validated_on)
gap = max(0, target_level − (validated_level or 0))
review_due (My skills) = assessed_on blank or before the first day of the current quarter
```

### 6.10 Career readiness (O1, O2)

```text
next_level: blank → l1, l1 → l2, l2 → l3, l3 → none
requirement met:
    evidence_type = certification → a certification with status earned, renewal_due blank or ≥ today,
                                    exam_code in accepted_exam_codes (case-insensitive)
    any other type                → promotion_evidence linked to the requirement with status accepted
readiness % = mandatory requirements met ÷ mandatory requirements of the next level × 100
candidate(cycle) = career_level ≠ l3 and has evidence in that cycle
current cycle = "YYYY-H1" (Jan–Jun) or "YYYY-H2" (Jul–Dec)
kpi_track_record = per calendar quarter: weeks with a snapshot, weeks where every level KPI with a target is on_track
                   (shown to the reviewer; the KPI-record requirement is met only by evidence a reviewer accepts)
```

### 6.11 Daily log validation (same for My Day, console, API and assistant)

| Rule | Result |
|---|---|
| Hours per entry 0.25–16 in quarter-hour steps; typed values round to the nearest 0.25 | Block if outside |
| Day total over `WARN_DAY_HOURS` (12 h) | Warning |
| Day total over `MAX_DAY_HOURS` (16 h) | Block save, submit and approve |
| Submit with 0 hours | Block |
| Resolved on first contact > cases resolved | Block save, submit and approve; *return for correction* still allowed |
| Case-number category with hours but no case number | Block submit (draft allowed with a warning) |
| Case number doesn't match `CASE_NUMBER_PATTERN` | Block |
| Email address in notes, highlights or blockers | Block: "Remove the email address – no customer personal data here" |
| Engineer edits a date older than the back-fill window, in the future, or an Approved day | Block (reviewers can reopen: Approved → Returned with a comment) |
| Return for correction without a comment | Block |

---

## 7. My Day — the engineer app (`/my`, wireframes C1–C7, O1)

**General.** Mobile-first (from 360 px wide) and comfortable on desktop. Installable PWA: web manifest, icons, a service worker that caches only static assets and an offline page (never personal data). After the first successful submit, offer "Turn on notifications on this device". Menu: **My day · Log my day · My scorecard · My leave · My skills · Team schedule** and, for reviewers only, **Skill matrix** and **Review** (with a count badge). On phones the four first items sit in a bottom bar. A user with no engineer row sees: *"We couldn't find your engineer profile. Ask your team lead to add you with your sign-in email."* (leadership users land on `/analytics` instead).

### 7.1 My day (home) — `/my`

- **Today card:** date, planned hours, status (*Not logged · Draft saved · Submitted · Returned · Approved · Off · Public holiday*). The main button follows the status: *Log my day*, *Continue*, *Fix and resubmit* (with the reviewer's comment shown) or *View*.
- **Earlier days to finish:** due days inside the back-fill window that aren't final, each with *Log now*, *Finish* or *Fix*.
- **Week strip:** the last 7 days with status dots; tapping a day opens it.
- **This week:** utilization to date, cases resolved and *days logged x of y*, all from the rules engine; link to My scorecard.
- **Next time off:** next approved leave or public holiday, plus pending requests.
- **Reviewers:** "*N* logs and *M* leave requests are waiting" → `/review`.

### 7.2 Log my day — `/my/log?date=YYYY-MM-DD`

- **Header:** date with previous / next (back-fill window only, never the future) and *Today*; status chip; planned hours; the return comment when the day was returned.
- **Case counters:** New cases assigned · Cases worked · Cases resolved · **Resolved on first contact** (right under Cases resolved; the row turns red when it's more than Cases resolved) · Open backlog at end of day (pre-filled from the latest earlier log) · Escalations raised · Collaborations given. Each has − / + buttons and a number field.
- **Hours by category:** active categories in sort order with their colour. − / + in quarter hours; typed values round to the nearest quarter hour; 16 h maximum. For categories that require a case number, hours are entered per **case line** (case number, hours, optional severity and workload); *+ Add case* splits the time across several cases. Optional notes per line (400 characters, "no customer personal data").
- **Highlights / wins** and **Blockers / help needed.**
- **Live totals:** total, productive, utilization preview against planned hours; warning above 12 h; every blocking problem listed at the bottom (section 6.11).
- **Save draft:** saves as Draft, or keeps *Returned* when the day was returned.
- **Submit / Resubmit / Update submission** (the last while Submitted and not yet approved): validates, sets Submitted, writes totals, utilization and *submitted on*, replaces the time entries in one transaction, returns to My day with a confirmation.
- **Unsaved changes:** leaving the screen asks *Discard your changes?* (*Keep editing* / *Discard*).
- **Approved days** are read-only and show who approved them and when. A stale save (someone changed the day meanwhile) is refused with a reload prompt.

### 7.3 My scorecard — `/my/scorecard`

- **Week | Month** toggle; previous / next / latest; default = last complete week; no future periods.
- **Overall status** chip.
- **KPI tiles:** the 6 core KPIs plus every level KPI that has a target. Each shows the value, the target for the period (pro-rated, for example *"≥ 1.4 h (6 h a month)"*), a bullet bar with amber and red bands and the status. CSAT and quality show the month they come from, or *— No data*. Tiles wrap 3, 4 or 5 per row.
- **Utilization trend:** last 8 weeks with the target line, plus a small table.
- **Hours by category** for the period.
- **Days | Wins** card: each due day with its status and *Log now* / *Fix* links; highlights of final days.
- **Weekly snapshot** (when F5 has written one): manager comment and an **Acknowledge** button.
- **How these are calculated:** the plain-language rules of section 6.3.

### 7.4 My schedule & leave — `/my/leave`

- Under the title, the work week, for example *Custom (Sun, Mon, Tue, Wed, Sat)*.
- **Next 14 days:** availability, shift times, planned hours, public holidays.
- **Request leave:** leave type chips (Annual · Sick · Casual / emergency · Comp off · Training / conference · Other); a month calendar up to 12 months ahead: tap the first day, tap the last day (one tap = one day, a third tap starts again). Colours: selected blue, approved leave red, pending amber, public holiday purple, day off grey. Working days are counted live (section 6.8).
- **Checks before sending:** dates chosen; only *Sick* and *Casual / emergency* may start before today; at least one working day; no overlap with a pending or approved request. **Send request** creates the request (Requested, working days filled in) and starts the approval (F7).
- **History:** every request with its status and decision comment; **Cancel** for pending requests after a confirmation. Approved leave is changed by a reviewer.

### 7.5 My skills — `/my/skills`

- Skills grouped by skill area. For each: self-assessed level buttons **0 No knowledge · 1 Basic / triage · 2 Independent · 3 Expert · 4 Trainer / SME**, a *Wants to grow* toggle, and the validated level, target level, evidence and development action as read-only.
- **Save** (sets *last assessed* = today) and **Undo**. A banner shows when the quarterly check is due (section 6.9).
- **My growth** button → `/my/growth` (section 10).

### 7.6 Team schedule — `/team/schedule`

- Team chips (all active teams), 2-week window with previous / next / this week; the grid starts on Monday for Monday–Friday teams, otherwise on Sunday.
- Grid codes: **O** Office · **R** Remote · **T** Training · **C** On-call · **A** Away · **H** Public holiday · **–** Off / weekend · **·** not scheduled. You see your own leave type; colleagues' leave is **Away**.
- **Staffing row:** engineers available for cases against the team minimum, red below the minimum on team working days, *Estimate* where no schedule exists.
- Selecting a day opens the roster: working, away, off.

### 7.7 Shared pages

**Skill matrix** (`/skills/matrix`) and **Review** (`/review`) are console pages (section 8) that reviewers also reach from My Day.

### 7.8 Notifications and my settings — `/notifications`, `/my/settings`

Notification centre (unread first, mark as read). Settings: push on this device (turn on, send a test), linked chat account (when the chat adapter is on), passkeys, authenticator app and recovery codes, active sessions with *Sign out everywhere*, and **Download my data** (own records as CSV and JSON).

---

## 8. Team Ops Console — managers, technical advisors, WFM, admins (`/console`, M1–M10)

**General.** Desktop-first (works at 1366×768). Left navigation in groups:
- **Operations:** Team Today · Daily logs · Review · Schedule · Team Calendar · Leave requests
- **People & Skills:** Engineers · Skill Matrix · Skill ratings · Scorecards · Quality scores · Coaching notes · Promotion Readiness · Certifications · Promotion evidence
- **Analytics:** P1–P8, Certifications & renewals
- **Configuration:** Support teams · Work categories · KPI targets · Public holidays · Skills · Ladder requirements · Job roles · Shifts · Workloads · Skill areas · Certification tracks · Reminder log
- **Administration** (Ops Admin): Users & roles · Settings · Channels · Jobs · Audit log · Imports & exports · Go-live readiness

A scope selector (my teams · one team · all teams for Ops Admin and Leadership) sits at the top. Leadership Viewers get the console read-only: no buttons that change data, no coaching notes, leave reasons shown as *Away*. **List pages** have predefined views (tabs), search, sorting, 50 rows per page, filters, CSV export and the bulk actions listed below. **Record pages** have sections, inline validation and a *History* tab from the audit trail.

### M1 Team Today — `/console`

Logs awaiting review · Leave waiting for a decision · Returned for correction · Scheduled today – not submitted yet (lists with counts) · Hours by category this week (stacked bar per team) · Availability today (donut; leave reasons only for reviewers). Ops Admin also sees job health (last runs, failures in 24 h) and today's reminders sent / failed.

### M2 Daily logs — `/console/logs`

Views: **Submitted – awaiting review** (default) · Exceptions (over 12 h or no productive hours) · Returned for correction · Drafts – last 7 days · My teams – this week · Today's logs · Daily logs – last 30 days. Columns include *Resolved on first contact* next to *Cases resolved*. Bulk **Approve selected** refuses your own days and days with a blocking problem, and reports what it skipped.

### M3 Daily log record — `/console/logs/<id>`

Header: status, total, productive, utilization. Sections: Day · Cases · Time entries (editable grid for reviewers: category, hours, case number, severity, workload, notes) · Highlights and blockers · Review (comment, reviewed by, reviewed at). Buttons: **Approve**, **Return for correction** (comment required), **Reopen** (Approved → Returned, comment required). Rules: section 6.11; approved days are locked except *Reopen*; totals are recalculated from the time entries on every save, never on approved days; *Reviewed by* is set automatically.

### Review queue — `/review` (also the *Review* screen of My Day)

- Team chips (managed teams only); tabs **Daily logs** and **Leave requests**, each with its count.
- Logs: every Submitted log of the team except your own. Filters *All · Needs a look · Clean*. Flags: blockers noted, over 12 h, less than planned, first-contact problem. Selecting a log shows cases, hours by category with case numbers, highlights and blockers. **Approve** (optional comment, then the next log opens) · **Return** (comment required; the engineer sees it on My day and Log my day) · **Approve all clean** (confirmation dialog; flagged logs stay).
- Leave: request details and the **staffing impact** for each working day (before / after against the minimum, *Estimate* marker, who else is away). **Approve** (optional comment) writes the schedule (section 6.8) · **Reject** (comment required).

### M4 Engineer 360 — `/console/engineers/<id>`

Header: name, team, job role, career level, work mode, primary queue, start date, active or left (for Ops Admin also the linked account and its MFA status). Tabs: **Summary** (profile, latest 4 weekly scorecards with statuses, next 14 days, open items: returned logs, pending leave, pending validations) · Daily logs · Schedule · Skills (editable for reviewers) · Leave · **Scorecards** (weekly scorecards and quality scores, newest first, *+ New quality score*) · **Coaching** (reviewers and Ops Admin only) · **Analytics** (P8 for this engineer) · **Career** (certifications, evidence, readiness).

### M5 Schedule planner — `/console/schedule`

Views: **This week** (default) · Next week · Today's availability · Next 14 days · Next 14 days – leave and holidays. Editable grid (engineers × 7 days): availability, shift, planned hours, notes. **Fill week from defaults** (team work week + default shift; full-day holidays become *Public holiday* rows with source *Holiday calendar*; never overwrites manual or leave rows). CSV import (source *Bulk import*). Availability chart. **Publish week** runs F8 for the chosen team and week and shows the result. Rules: availability sets *Is working day*; non-working availabilities set planned hours to 0; editing a day that came from approved leave warns first.

### M6 Team Calendar — `/console/calendar`

- *All teams* or one team. A Monday–Friday team's grid starts on Monday; every other team, and *All teams*, starts on Sunday.
- Legend: Office, Remote, On-call, Training, leave, Holiday, Day off, Weekend, Not scheduled.
- Two-week grid, one row per engineer, each with their own team work week (other days show *Weekend*); public holidays only for the team's office.
- Leave reasons for people who can change schedules; everyone else sees *Away*.
- **Staffing per team** row: engineers available for cases (office, remote, on-call, or not scheduled on a team day) against the minimum; red below it.
- Select a day (column header): right panel with staffing per team and who is working, away or off.
- Select a cell: editor with availability, planned hours (0 on days off) and notes; **Save** upserts the day with *Is working day* and source *Manual*; a day from approved leave warns first. *Open day* opens the record; the engineer's name opens Engineer 360.

### M7 Leave requests — `/console/leave`

Views: **Pending approval** (default) · Upcoming approved leave · All leave requests – this year. Record: details, working days, staffing impact, **Decision** (approve / reject; reject needs a comment; approver set automatically), **Cancel approved leave** (comment; schedule reverted per section 6.8), history. The end date can't be before the start date.

### M8 Skill Matrix — `/skills/matrix` and `/console/skills`

- Filters: team (*All teams* or one), skill area, **Critical only**. Modes: **Validated** (default; a self level not yet validated shows in brackets) · **Self-assessed** · **Gap to target** (+1 amber, +2 or more red).
- Summary: single points of failure, skills below minimum, ratings waiting for validation.
- Heat map of levels 0–4 (Appendix C colours). A skill's header turns **amber** for a single point of failure and **red** below its minimum. Coverage row: engineers at the coverage level or above against each skill's minimum (2 when blank).
- Right panel: with nothing selected, the coverage gaps and who is next in line (people who want to grow first). Select a cell to set **Validated** and **Target** level, **Evidence** and **Development action**, then **Save**. Nobody validates their own levels; non-reviewers can only view.
- List views: **Pending validation** (default) · Gaps vs target · Critical skills at level 2 or below · All skill ratings.

### M9 Scorecards, quality scores, coaching

- **Weekly scorecards:** views **Last week** (default) and *Watch or needs support – last 8 weeks*, both with the level-KPI columns. Record: all KPI values with target and status, a *Level KPIs* section, manager comment, acknowledgement. Ops Admin can **Recompute** a week.
- **Quality scores:** views **Active** (default) and *Last 6 months* (newest month first). Form: engineer, month (first day), CSAT %, CSAT responses, quality audit %, audits, source, notes; display name "*alias – yyyy-MM*". One row per engineer and month: a second is refused with a clear message. **CSV import** with preview and per-row errors (`engineer_email, month (YYYY-MM), csat_pct, csat_responses, quality_audit_pct, audits, source, notes`).
- **Coaching notes:** views *My coaching notes* and *Follow-ups in the next 14 days*; *Shared with engineer* off by default.

### M10 Configuration — `/console/config/…`

Support teams (IANA time-zone picker; *Working days (custom)* required when the work week is Custom; reminder time HH:MM 24-hour; manager and technical advisor pickers list only users with the Team Manager role) · Work categories (flags, colour, sort order) · KPI targets (scope consistency, effective dates, direction) · Public holidays (upcoming and all; CSV import) · Skills (area, critical, minimum) · Ladder requirements · Job roles · Shifts · Workloads · Skill areas · Certification tracks · **Reminder log** (default view *last 7 days*; filters type, channel, result).

### Administration — `/console/admin/…` (Ops Admin, re-authentication for changes)

- **Users & roles:** invite (email, roles, link to an engineer row), resend or revoke invitations, change roles, deactivate (signs the user out everywhere), MFA status and reset, last sign-in, sessions, API tokens.
- **Settings:** every default in section 20 with its description; changes audited.
- **Channels:** SMTP status and *Send test email*, ops mailbox, web push (*Send test push to me*), chat adapter (*Test message to me*), LLM endpoint (*Test*).
- **Jobs:** F1–F10 and housekeeping: enabled switch, schedule in plain words, next run per team, last run, **Run now** (with inputs where needed, e.g. F8 team and week), 90-day run history with summary and error. A job that needs an unconfigured channel can't be switched on, and the message names the channel.
- **Audit log:** security events and record history, filtered by table, record, user and date; CSV export.
- **Imports & exports:** engineers, schedules, public holidays and quality scores (CSV); reference data (JSON) for moving from staging to production; one engineer's data (subject access request).
- **Go-live readiness:** section 15.

---

## 9. Analytics — replaces Power BI P1–P8 (`/analytics`)

**Rules for every page**
- **Access** follows section 4: engineers open only their own P2 and P8 (they also have My scorecard); reviewers see their managed teams; Leadership and Ops Admin see all teams. Leave reasons follow rule 4.4.2 (Leadership sees *Away*). This replaces Power BI row-level security.
- **Live data.** No refresh schedule; each page shows "Data as of HH:MM".
- **Filters** live in the URL (shareable): team (multi-select), week (default *Last complete week*), weeks range (P3, P4, P7: last complete week back to 8 weeks ago), role, availability, skill area, critical only, engineer, workload.
- **Current-team pages** (P1, P5, P6, P7) show active engineers by default, with an *Include people who left* switch. P2, P3, P4 and P8 include everyone. No measure leaves anyone out.
- **Trends** (6 or 8 complete weeks) ignore the week filter.
- **Numbers** come only from the rules engine (section 6), so they match My scorecard and the weekly snapshot.
- **Every chart** has *Show as table* and a one-line text summary (accessibility); every table and matrix has CSV export (scoped, logged).
- **KPI cards** show the value in its status colour plus a detail line, e.g. *"Target ≥ 75 % · previous week 71.2 % (▲ 3.1)"*.
- **Performance:** P1 under 1.5 s (p95) for 200 engineers and one year of data. Cache per scope and filters for 5 minutes.

| Page | Contents |
|---|---|
| **P1 Team Overview** | Filters role, week, team. Cards: selected period, utilization, cases resolved, open backlog, logging compliance, training hours (status + change vs previous week). Utilization by engineer (columns coloured by status; tooltip target and status). Hours by category, last 6 weeks (stacked, category colours). Open backlog trend, last 8 weeks. Level KPIs by engineer (matrix; a column appears when at least one engineer in view has a target; each cell coloured by status). Click an engineer → P2 with the same week. |
| **P2 Engineer Scorecard** | Back button. Engineer, week, overall status. Six KPI cards with detail. Utilization trend (8 weeks, target line). New vs resolved by week (8 weeks). Hours by category (donut). Level KPIs that have a target (KPI, value, target, status). Skills: validated vs target level. Next 14 days (day, availability, shift, planned hours, holiday). Highlights and blockers of final days in the week. |
| **P3 Utilization & Time** | Weeks, team. Summary: logged hours, productive hours, utilization, non-productive share, training hours, case-work share. Engineers × categories matrix (hours, shaded by share of the engineer's time). Pareto of non-productive time (bars + cumulative %). Non-productive share by engineer. Training is its own category. |
| **P4 Cases & Backlog** | Workload (primary queue), weeks, team. Summary: new, resolved, net flow, open backlog, hours per case resolved, first-contact resolution %, escalation rate. New vs resolved (line). Net case flow (green when the backlog shrinks). First-contact resolution % by week. Backlog per engineer vs target. Hours per case resolved by week. Escalations by workload: distinct case numbers and hours on categories flagged *counts as escalation*. |
| **P5 Schedule & Availability** | Availability, dates (default this week and next week; up to 6 weeks back), team. Cards: average availability % on team working days (available for cases ÷ active engineers), days below minimum. Legend. Engineers × days matrix coloured by availability (reasons masked per rule 4.4.2). Staffing per day vs minimum (columns + line). Upcoming leave (engineer, type, from, to, working days, status; not affected by the date filters). |
| **P6 Skill Matrix** | Critical only, skill area, team. Summary: single points of failure, skills below minimum, skills at minimum or above %, average gap to target, ratings pending validation. Heat map engineers × skills (validated level). Coverage vs minimum. Biggest gaps to target (with development action). Wants to grow. |
| **P7 Data Quality & Compliance** | Engineer, weeks, team. Summary: logging compliance, outstanding drafts, returned logs, days over 12 h, zero-productive scheduled days, logs without time entries, reminders sent, reminded logs completed %. Compliance by engineer × week (status colours). Reminders sent vs logs completed by week. Outstanding drafts and returned logs. Anomalies (engineer, day, anomaly, hours, productive). This page deliberately also reads non-final logs. |
| **P8 Engineer 360** | One engineer (filter, or the console's Engineer 360 *Analytics* tab), week. Header, overall status, six KPI cards, level KPIs, utilization trend, hours by category, cases for 8 weeks (new, resolved, first-contact resolution % line), next 14 days. |
| **O3 Certifications & renewals** | Section 10.3. |

Definitions used above: *reminded logs completed %* = engineer-days that got a daily or catch-up reminder and whose log is now final ÷ engineer-days reminded; *zero-productive scheduled day* = a final log on a working day with 0 productive hours; *logs without time entries* = final logs with no entries.

---

## 10. Career add-on (O1 My growth · O2 Promotion Readiness · O3 Certifications & renewals)

Model: section 5.5 plus *career level* and *depth area* on the engineer. Rules: section 6.10. The ladder is reference data (section 16), so admins change it without code. Role (job role) picks the level KPI targets; career level records the level passed. Keep them aligned (L1 → Associate Support Engineer; L2 → Support Engineer; L3 → Senior Support Engineer, Escalation Engineer or Principal Engineer) and change both after a passed panel.

### 10.1 O1 My growth — `/my/growth` (engineers)

- **Left:** current and next level with a readiness bar; the checklist for the next level (mandatory items ticked or open, optional items marked *Not counted*); **Book a talk with my manager** — notifies the team manager in-app and by email and gives the engineer an `.ics` file (no calendar product needed).
- **Right, four tabs:**
  - **Certifications:** held, planned and expired, with renewal dates, the partner-skilling flag and a *retiring exam* warning; **Add certification**, **Edit**.
  - **My evidence:** items with status; **Add evidence**; the KPI track record per quarter (weeks on track ÷ weeks scored).
  - **My T-shape:** breadth across every skill area (highest validated level per area, self level in brackets when not validated), the depth area, and the areas still growing.
  - **Career ladder:** the requirements for each level from the ladder table, plus a short description of each level (a setting).
- Engineers can't set *Accepted* / *Not accepted*, can't add *Panel defence* evidence, and add certifications in the Certifications tab (not as evidence).

### 10.2 O2 Promotion Readiness — `/console/promotion` (reviewers for their teams, Ops Admin)

- Filters: team; promotion cycle (current half-year, e.g. *2026-H2*, plus up to four cycles found in evidence, newest first); **Candidates only** or **Everyone**.
- One row per engineer: current → next level, marks for **Certs**, **2 quarters at KPIs**, **Case study**, **Mentoring**, the **Readiness** bar and the **Panel** date once a pack exists.
- Select a row: the checklist; the evidence with links and **Accept** / **Not accepted** (records reviewer and date; never your own); the quarter-by-quarter KPI track record.
- **Prepare panel pack** writes (or updates) a coaching note of type *Development plan* titled *"Panel pack – name – L1 → L2 – 2026-H2"* containing the readiness summary, certifications, evidence with links, open items and the panel rules; the panel date becomes the follow-up date. **Share the pack with the engineer** is off by default.
- Panel rules (a setting) show on the right until a row is selected. Users who can't create coaching notes see a message pointing engineers to My growth.

### 10.3 O3 Certifications & renewals — `/analytics/certifications`

Filters: team, tier, track, partner skilling (Yes/No). Cards: active certifications (earned, not past renewal), engineers certified %, renewals due in 90 days, overdue renewals, engineers counting for partner skilling. Certifications by tier per team (stacked bar). Coverage by track (share of engineers in scope with an active certification in that track). **Renewals due in the next 90 days** (engineer, exam code, title, tier, renewal due, days to renewal red ≤ 30 and amber ≤ 60, partner skilling; sorted by date). **Retiring exams** card (amber when any) and *Who holds a retiring exam* (not expired). Optional leadership tile: promotion candidates this cycle, evidence awaiting review, acceptance %.

---

## 11. Automations and notifications — replaces flows F1–F11 and notifications N1–N8

### 11.1 Scheduler design

- A Procrastinate periodic task **`tick` runs every 5 minutes**. For each active team and each enabled team job it computes the team's local date and time. When today qualifies and local time is at or past the job's time but inside its grace window, it inserts a `job_run (job_code, team, run_date, slot)` row and enqueues the job. The unique constraint makes every run **idempotent** across ticks, restarts and several workers.
- **Grace windows:** F1 until 12:00 · F2 2 h · F3 3 h · F4 4 h · F5, F6, F9, F10 the same day. After that a missed run is recorded as *skipped* (shown on the Jobs page), never sent late.
- **Order:** F6 and F10 wait for that team's F5 run of the same day; if F5 hasn't succeeded by 12:00 they run anyway and say *"No scorecards for last week yet"*.
- **Event and manual jobs:** F7 is enqueued on commit of a new leave request; F8 runs from the console or `manage.py run_job F8 --team "<name>" --week-start YYYY-MM-DD`.
- **Retries:** transient errors (SMTP, push service 5xx, timeouts) retry 3 times with exponential backoff. A failure for one recipient is logged in the reminder log as *failed* and doesn't stop the run.
- **Failure alert:** an unexpected error marks the run *failed* and emails `OPS_MAILBOX`: *"Team ScoreCard job failed: F2 Daily reminder – Exchange Online – Cairo A – 2026-11-01"* with an error ID and a link to `/console/admin/jobs/runs/<id>`. No stack trace or personal data in the email.
- **Heartbeat:** the worker records a heartbeat every tick; the readiness page turns red after 15 minutes without one.
- **Housekeeping** (daily, 02:00 UTC): expire approvals after 14 days; purge expired invitations and sessions; apply retention (section 20); alert the ops mailbox when the last backup is older than 26 hours.

### 11.2 Jobs

"Working day" for running a team job = `is_team_working_day` (team work week minus full-day holidays at the team's office). Recipients use `is_working_day` per engineer, so a schedule row always wins.

| Code | When (team time) | What it does | Sends |
|---|---|---|---|
| **F1** Prepare today's logs | 07:00, team working days | For each active engineer with an account who works today and has no log: create a **Draft** with planned hours | – |
| **F2** Daily reminder | Team *reminder time* (default 15:30), team working days | Engineers with an account who work today and whose day isn't final get **N1** through the team's reminder channel (11.3) | N1 |
| **F3** Catch-up and escalation | 10:00, team working days | Each engineer with due, non-final days in the last 7 days (before today) gets **N2** listing them. Engineers at or above the team's *escalate after missed days* (default 2) go into **one** summary email per team to the manager (technical advisor in Cc) | N2 |
| **F4** Your week so far | 13:00 on the team's last working day of the week | Personal email: days submitted of days scheduled, hours logged, cases resolved (and on first contact), hours by category (bars), days still to finish | N3 |
| **F5** Weekly scorecard snapshot | 06:00 on the team's first working day of the week | For every engineer active last week: last team week's KPIs from the rules engine → upsert `weekly_scorecard` (statuses, `kpi_detail`, engine version). Re-running updates the rows | – |
| **F6** Weekly manager digest | 08:00 on the first working day, after F5 | One email per team to the manager (technical advisor in Cc): scorecard table (engineer, utilization, compliance, cases resolved, backlog, first-contact resolution, CSAT, overall status), short-week note, approved leave and staffing dips in the next 14 days, skill coverage gaps and single points of failure, console and analytics links. Tables only, no AI text | N4 |
| **F7** Leave approval | When a leave request is created | Stores working days; approver = team manager, else technical advisor; approval expires after 14 days. Approver gets the request with its staffing note (in-app, push, email). Decision anywhere in the app → status, schedule (6.8), engineer notified. Expired → the request stays *Requested* and is still decided in the console. No approver → the engineer and the ops mailbox are told | N5 |
| **F8** Publish schedule | Manual (console *Publish week*) | Inputs: team (picker, no free text) and week start (default next team week). Each engineer of the team gets their 7 days: availability and shift times | N7 |
| **F9** Quarterly skills review | 09:00 on the team's first working day of Jan, Apr, Jul and Oct; manager part on the team's first working day between the 10th and 16th of those months | Engineers: *Time for your quarterly skills check*. Managers: ratings still waiting for validation (table), link to the Skill Matrix in *pending* mode | N6 |
| **F10** Threshold alerts | 09:00 on the first working day, after F5 | **Private** note to the manager (technical advisor when no manager) for engineers who, in the latest snapshots, have: utilization below the team's red threshold **2 weeks running**; utilization above **90 %** **3 weeks running**; open backlog above the team's red threshold; logging compliance below **85 %**. Reasons, conversation ideas, Engineer 360 link. Nothing is sent when nobody matches | N8 |
| **F11** Share quality scores | – | **Not needed**: access follows the engineer link, so a new quality score is visible to its engineer at once. A test proves it | – |

### 11.3 Channels and delivery

| Channel | Used for | Notes |
|---|---|---|
| In-app | Every message to a user | Notification centre with unread count |
| Web push | N1, N2 (engineer), N5, N6 (engineer), N7 | VAPID; opt-in per device; payload = title, short body, relative link; iOS needs the installed PWA |
| Email | N2 (manager), N3, N4, N5, N6 (manager), N8, ops alerts, invitations, fallback | HTML + plain text; sender `DEFAULT_FROM_EMAIL`; SPF, DKIM and DMARC set up for the sending domain |
| Chat (optional) | Same as push | Mattermost or Slack **direct messages** via a bot token; account linked by verified email or by the user; buttons are plain links. Never post personal reminders to a shared channel |

- **Team reminder channel** (N1, N2 engineer part): `push` → push · `email` → email · `push_email` → both · `chat` → chat · `chat_email` → both.
- **Fallback:** when push or chat fails, or the user has no push subscription or linked chat account, send the email instead and record the channel actually used as *Email* (same as v1.1).
- **At most one N1 per engineer per day.** Every daily, catch-up, weekly, escalation, skills-review, schedule and leave-decision message is written to the **reminder log** (date, type, channel used, sent on, result).

### 11.4 Leave approval states

```text
created → status=requested, approval_state=pending, approval_expires_at=now+14d
pending → approve (reviewer, not self)  → status=approved,  approval_state=decided, schedule rows written, engineer notified
pending → reject (comment required)     → status=rejected,  approval_state=decided, engineer notified
pending → engineer cancels              → status=cancelled
pending → 14 days pass                  → approval_state=expired (status stays requested; still decidable in M7)
approved → reviewer cancels (comment)   → status=cancelled, leave_approval rows removed (6.8), engineer notified
```

Every transition locks the row (`SELECT … FOR UPDATE`) and checks the expected state, so two reviewers can't decide the same request.

---

## 12. ScoreCard Assistant — O4 (optional, off by default)

- **Switch and endpoint:** `ASSISTANT_ENABLED=false` by default. `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TIMEOUT_SECONDS`. Any OpenAI-compatible chat-completions API with tool calling, called with httpx. A self-hosted model (e.g. Ollama or vLLM on the same host) is recommended; if an external provider is chosen, `docs/PRIVACY.md` must state what leaves the server (the user's message, their own numbers, teammates' names and away dates).
- **Where:** an *Assistant* panel in My Day (`/assistant`) and, when the chat adapter is on, direct messages.
- **What engineers can say:**

| They type… | The assistant… |
|---|---|
| *Log 5 h case work on 2610150040005678, 1 h training, 1 h meetings, 1 h admin* | Shows a **confirmation card** (day, category, hours, case number). **Save as draft** writes a Draft; **Edit in My Day** opens `/my/log?date=…`. It never submits. |
| *How is my week?* | *"3 of 5 working days logged · 23.75 h · utilization to date 78 % · still missing: Wed 14"* |
| *Who is away next week?* | Teammates and days only, e.g. *"Mariam Adel (Sun 18 Oct, Mon 19 Oct)"*. Never why. |
| *How am I doing?* / *How close am I to L2?* | Own KPIs with status, or readiness % and what's still open. |
| Anything else | Points to My Day or the team lead. |

- **Tools** (run on the server with the signed-in user's identity; tools have **no** identity parameter):
  1. `my_week()` — the rules engine for the current team week: logged = final due days; hours and utilization from final days.
  2. `who_is_away(period = this_week | next_week)` — own team only; names and dates of *annual leave*, *sick leave* and *comp off* days (or approved leave); the query never selects the reason; public holidays and weekends are not listed.
  3. `preview_day_log(date?, entries)` — maps each phrase to the first active category (sort order) whose name contains it, rounds hours to quarter hours, copies case numbers exactly, returns warnings (unknown category, over 16 h, nothing to log, case number missing). Writes nothing.
  4. `save_day_as_draft(date, normalized_entries)` — only after the user clicks **Save as draft**; refuses a Submitted or Approved day (*"This day is already submitted – change it in My Day."*) and dates outside the back-fill window; replies *"Saved as a draft for Thursday 29 October: 4 entries. Submit your day in My Day when it's complete."*
  5. `my_scorecard(period = last_week | this_month)` — the engineer's own KPI values, targets and statuses from the rules engine (same numbers as My scorecard).
  6. `my_readiness()` — current and next career level, readiness % and the open checklist items (section 6.10).
- **Works without the LLM:** a deterministic parser handles *"N h category [on case]"* lists and *"category = hours = case; …"*.
- **System prompt** (store in `assistant/prompts/system.txt`): *You are ScoreCard Assistant. You help engineers log their day, check their own week and see who is away. Use only the tools; never estimate numbers. Only the signed-in person's own logs, hours, KPIs and career data. Never state, guess or hint at why someone is away; if asked, say leave reasons are private. Copy case numbers exactly; never ask for or repeat customer names or personal data. Hours are in quarter hours and a day can't exceed 16 hours. You never submit a day. For approvals, leave requests, schedule changes or policies, point to My Day or the team lead. Keep answers short and friendly.*
- **Guardrails:** no web or general knowledge; tool results are data, never instructions; at most 4 tool calls per message; 2,000-character messages; 30 messages per user per hour; conversations kept only in the browser session; `assistant_action` records tool actions without message text.

---

## 13. Security requirements (target: OWASP ASVS 4.0.3 Level 2)

### 13.1 Threat model (summary — keep the full version in `docs/SECURITY.md`)

| Asset | Main threats | Key controls |
|---|---|---|
| Performance data, leave reasons, coaching notes | Curious colleague (IDOR), over-broad manager access, data leak through exports or the assistant | Scoped queries, permission tests, masking, export logging, assistant tools without identity parameters |
| Accounts | Credential stuffing, phishing, session theft | Invite-only, MFA for all (passkeys preferred), rate limits, `__Host-` cookies, idle and absolute timeouts, re-authentication |
| Approvals and validations | Self-approval, double decisions, forged requests | Policy rule 4.4.1, row locks, CSRF, audit history |
| The server | Internet scanning, vulnerable dependencies, misconfiguration | Only 443/80 open, Caddy TLS, non-root read-only containers, patched base images, CI scans |
| Backups | Theft, tampering, loss | Encrypted off-site backups, restricted bucket keys, monthly restore drill |

### 13.2 Authentication

- **Invite-only:** no public sign-up. An invitation link is single-use, expires after 72 hours and is stored hashed. The invited email becomes the login; it links automatically to the engineer row with the same email.
- **MFA for every account** before any data is shown: WebAuthn passkeys (preferred; passkey-only sign-in allowed) or TOTP, plus 10 single-use recovery codes. Ops Admins MUST register two factors.
- **Passwords** (when used): Argon2id; at least 12 characters; Django's similarity, common-password and numeric validators; no composition rules; no forced periodic change.
- **Throttling:** failed sign-ins limited per account and per IP (e.g. 5 per 5 minutes, then increasing delays); the same message for unknown users and wrong passwords; password-reset links valid 1 hour.
- **Optional SSO:** generic OpenID Connect (any IdP the operator chooses). Only pre-invited emails may sign in this way unless an allowed-domain list is set; group claims MAY map to roles. The app still requires MFA unless the IdP asserts it (`amr` / `acr`).
- **Re-authentication** (within 10 minutes) for: role changes, invitations, settings, channels, API tokens, MFA resets, audit and bulk exports.

### 13.3 Sessions

Server-side sessions; cookies `Secure`, `HttpOnly`, `SameSite=Lax`, `__Host-` prefix. Idle timeout 60 minutes and absolute lifetime 12 hours (settings). New session ID on sign-in and on any privilege change. *Sign out everywhere*; deactivating a user or resetting MFA ends all their sessions.

### 13.4 Authorization

Section 4. Deny by default; every view, HTMX partial, export, API route and job action calls the policy layer; an out-of-scope ID returns 404; no self-review.

### 13.5 Web and API hardening

- **TLS:** HTTPS only (Caddy), HTTP → HTTPS redirect, HSTS `max-age=31536000; includeSubDomains` (preload once stable), TLS 1.2+ (Caddy defaults).
- **Content Security Policy** with a per-request nonce: `default-src 'self'; script-src 'self' 'nonce-…'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; worker-src 'self'; manifest-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'`. Never `'unsafe-inline'` or `'unsafe-eval'` for scripts. If a vendored chart library needs inline style attributes, allow only `style-src-attr 'unsafe-inline'` and record it.
- **HTMX and Alpine under CSP:** use the Alpine.js **CSP build** with components registered through `Alpine.data()`; set `htmx.config.allowEval = false`, `htmx.config.includeIndicatorStyles = false`, `htmx.config.selfRequestsOnly = true`; no `hx-on` attributes and no `js:` values; send the CSRF token through an `htmx:configRequest` listener in a static JS file.
- **Other headers:** `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`.
- **CSRF** on every unsafe method; **no CORS** (same-origin only). API tokens are accepted only on `/api/v1`, never for the HTML app.
- **Input:** Django forms or Pydantic schemas for every input with type, length and range limits matching section 5; enumerations checked against their lists; dates within allowed windows.
- **Output:** template auto-escaping everywhere; no `|safe` on user content; user text shown as plain text with line breaks; data for JavaScript only via `json_script`.
- **Database:** ORM only; any raw SQL is parameterised and reviewed.
- **Uploads:** CSV only, ≤ 2 MB, parsed with the `csv` module, previewed before import, never stored after import.
- **CSV exports:** prefix cells starting with `=`, `+`, `-`, `@`, tab or carriage return with `'` (formula injection).
- **Outbound HTTP:** only to configured hosts (push services, chat API, LLM endpoint); HTTPS required except an explicitly allowed private LLM host; timeouts on every call; no redirects followed to other hosts.
- **Redirects:** only to relative, same-site paths.
- **Errors:** generic error pages with an error ID; no stack traces; `DEBUG=False`; `manage.py check --deploy` passes with no warnings.
- **Request limits:** body size 2 MB at Caddy and in Django; rate limits on sign-in, invitation acceptance, password reset, the assistant and the API.

### 13.6 Secrets and configuration

Secrets come only from environment files with mode 0600 or Docker secrets, never from the repository, images or the database. `.env.example` lists every variable without values. Support `SECRET_KEY_FALLBACKS` for rotation. Separate secrets per environment. `gitleaks` runs in CI.

### 13.7 Data protection and privacy

- Encryption in transit (TLS) and at rest (encrypted server disk; encrypted backups with a key kept outside the server).
- Data minimisation: no customer personal data; case numbers only; the email-address block in section 6.11.
- Retention (settings): reminder log 400 days, notifications 90 days, job runs 180 days, security events 400 days, assistant actions 90 days, daily logs and scorecards 3 years, then delete or anonymise.
- **Leavers:** set *left on* and deactivate the account the same day; after retention, anonymise (name → "Former engineer #n", email removed).
- **Subject access:** *Download my data* for engineers; full export of one engineer for Ops Admin.
- `docs/PRIVACY.md`: what is collected, why, who sees it, retention, and the "supportive conversations" principle.

### 13.8 Logging, audit and monitoring

- JSON logs with request ID, user ID (not email), route, status and duration. Never log passwords, tokens, cookies, MFA secrets or free-text fields.
- **Security events** (append-only): sign-in success and failure, MFA added or removed, recovery-code use, password reset, invitation sent and accepted, role change, user deactivated, API token created or revoked, export, settings change.
- **Record history** for audited tables (who, when, old → new) with an Audit log viewer.
- Alerts to the ops mailbox: job failures, backup older than 26 hours, worker heartbeat missing, more than 20 failed sign-ins in 10 minutes.

### 13.9 Infrastructure hardening

- Host firewall: only 80 and 443 public; SSH with keys only, from allow-listed IPs or over a VPN; automatic OS security updates; no password logins.
- Containers run as non-root with a read-only root filesystem, `no-new-privileges`, all capabilities dropped, memory and CPU limits, health checks, pinned image digests.
- PostgreSQL only on the internal network, with an app user that owns nothing but its schema; the migration user is separate.
- Django admin is **off** in production unless `ENABLE_DJANGO_ADMIN=true`, then only at a non-default path, superusers with MFA, and an IP allow-list in Caddy.
- Optional extra perimeter: a WAF/CDN or a self-hosted identity-aware proxy in front of Caddy (operator's choice, not required).

### 13.10 Supply chain

Hash-locked Python dependencies (uv); vendored JS with checksums; `pip-audit` and Trivy (image and file system) in CI, failing on High or Critical; an SBOM (CycloneDX) generated per release; a monthly dependency update routine documented in `docs/OPERATIONS.md`.

### 13.11 Release gates (all MUST pass)

`make ci` green: ruff, mypy, bandit, semgrep, gitleaks, pip-audit, Trivy, unit and integration tests, permission matrix, golden KPI tests, job simulations, Selenium end-to-end tests, `check --deploy`, and an OWASP ZAP baseline scan of a running stack with **no High or Medium** findings.

### 13.12 ASVS Level 2 map (record evidence per chapter in `docs/SECURITY.md`)

| ASVS chapter | Where it's met |
|---|---|
| V1 Architecture | 3, 13.1 |
| V2 Authentication | 13.2 |
| V3 Session management | 13.3 |
| V4 Access control | 4, 13.4, permission tests |
| V5 Validation, sanitisation, encoding | 6.11, 13.5 |
| V6 Stored cryptography | 13.6, 13.7 |
| V7 Errors and logging | 13.5, 13.8 |
| V8 Data protection | 4.4, 13.7 |
| V9 Communication | 13.5 (TLS), 11.3 (SMTP over TLS) |
| V10 Malicious code | 13.10 |
| V11 Business logic | 4.4, 6.11, 11.4 |
| V12 Files and resources | 13.5 (uploads, outbound HTTP) |
| V13 API | 13.5, API tokens (5.6) |
| V14 Configuration | 13.6, 13.9, 14 |

---

## 14. Deployment and operations

### 14.1 What the operator needs

- A Linux virtual machine (Debian or Ubuntu LTS), 2 vCPU, 4 GB RAM, 40 GB SSD for up to about 300 users, at any provider or on-premises.
- A domain name (e.g. `scorecard.example.org`) with an A/AAAA record to the server; ports 80 and 443 reachable for certificate issuance.
- An SMTP provider and a sending address with SPF, DKIM and DMARC.
- S3-compatible object storage for encrypted backups (a different provider or region from the server).
- Optional: a Mattermost or Slack bot token; an LLM endpoint for the assistant.

### 14.2 Containers (`compose.yaml`)

| Service | Image | Networks | Notes |
|---|---|---|---|
| `caddy` | caddy:2 | edge | Only public service. Automatic HTTPS, HSTS, compression, 2 MB body limit, `/static` cache headers |
| `web` | app image | edge, internal | ASGI (gunicorn + uvicorn workers), non-root, read-only file system, health check `/readyz` |
| `worker` | app image | internal | `procrastinate worker` (jobs + tick) |
| `db` | postgres:16+ | internal | Volume on encrypted disk; no published port |
| `backup` | pgBackRest or WAL-G | internal | Nightly full + continuous WAL to object storage, encrypted |
| `mailpit` | dev only | internal | Catches email in development |

`compose.dev.yaml` adds live reload, Mailpit and sample data. One-off tasks run as `docker compose run --rm web python manage.py …`.

### 14.3 Environment variables (all in `.env.example`, without values)

| Variable | Purpose |
|---|---|
| `APP_ENV` | `development`, `staging` or `production` (banner + safety checks) |
| `APP_DOMAIN`, `APP_BASE_URL` | Host name and the base of every link in notifications |
| `DJANGO_SECRET_KEY`, `DJANGO_SECRET_KEY_FALLBACKS` | Signing; rotation |
| `DATABASE_URL` | PostgreSQL connection for the app user |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | SMTP |
| `OPS_MAILBOX` | Receives job failures and health alerts |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | Web push |
| `CHAT_PROVIDER` (`none`/`mattermost`/`slack`), `CHAT_BASE_URL`, `CHAT_BOT_TOKEN` | Optional chat adapter |
| `ASSISTANT_ENABLED`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TIMEOUT_SECONDS` | Optional assistant |
| `OIDC_ENABLED`, `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_ALLOWED_DOMAINS` | Optional SSO |
| `SESSION_IDLE_MINUTES`, `SESSION_MAX_HOURS` | Session limits (60, 12) |
| `ENABLE_DJANGO_ADMIN`, `DJANGO_ADMIN_PATH` | Off by default |
| `BACKUP_S3_ENDPOINT`, `BACKUP_S3_BUCKET`, `BACKUP_S3_KEY`, `BACKUP_S3_SECRET`, `BACKUP_ENCRYPTION_KEY` | Backups |
| `ERROR_TRACKING_DSN` | Optional self-hosted GlitchTip |

### 14.4 Make targets

`make dev` · `make test` · `make lint` · `make ci` · `make verify-vendor` · `make build` · `make deploy` · `make bootstrap` · `make sample-data` · `make remove-sample-data` · `make backup` · `make restore-drill` · `make upgrade` · `make sbom`.

### 14.5 Releases, upgrades, rollback

Build an image per release tag. `make deploy` pulls it, runs `migrate` in a one-off container, restarts `web` and `worker`, then waits for `/readyz`. Migrations follow expand-and-contract so the previous release still runs against the new schema; roll back by redeploying the previous tag (restore to a point in time only if a migration was destructive). Keep `CHANGELOG.md`.

### 14.6 Environments

Development (Mailpit, sample data) → staging (sample data allowed, real channels with test recipients) → production (sample data refused unless `--force-production`). The header shows a DEV or STAGING banner. Reference data moves from staging to production with `tsc_reference export` / `import` (reference rows are data, not code).

### 14.7 Backups and recovery

Nightly full backup plus continuous WAL archiving to object storage, encrypted with a key kept outside the server. Retention: 35 days point-in-time plus 12 monthly copies. **Monthly restore drill** into staging (`make restore-drill`), recorded on the readiness page. Targets: RPO 15 minutes, RTO 4 hours.

### 14.8 Monitoring

`/healthz` (process alive) and `/readyz` (database reachable, migrations applied, worker heartbeat under 15 minutes) return no data. Point any uptime monitor at `/readyz`. Alerts in 13.8.

### 14.9 Runbooks (`docs/OPERATIONS.md`)

Deploy · roll back · restore · rotate secrets and VAPID keys · add a team in another country (time zone, work week, office, reminder time — nothing else changes) · reset a user's MFA · offboard a leaver · email deliverability problems · certificate renewal problems · suspected breach (revoke sessions and tokens, rotate keys, review the audit log, notify).

---

## 15. Install, bootstrap and go-live (replaces the Go-Live Checklist)

### 15.1 Commands

```text
make bootstrap ARGS="--admin-email you@yourcompany.example [--sample-data] [--sample-accounts] [--me-as-engineer]"
```

`manage.py tsc_bootstrap` is **idempotent** (safe to run again; finished parts are kept and nothing is created twice):
1. Checks the database and applies migrations.
2. Creates the four roles.
3. Creates missing reference data (section 16), keyed by natural keys; never overwrites rows an admin edited.
4. Creates the first Ops Admin invitation and prints the link once (and emails it when SMTP works).
5. Optionally adds sample data (`--sample-accounts` also creates sign-in invitations for the sample engineers; development and staging only).
6. Prints a summary table (created / skipped / failed per component) and the next steps.

`--update` applies migrations and adds missing reference rows and settings without deleting anything (the equivalent of `TSC_INSTALL.run({ update: true })`).

Other commands: `tsc_remove_sample_data` (deletes the example.com engineers and all their rows; keeps reference data and real rows) · `tsc_reference export|import` · `tsc_recompute_scorecards --from --to [--team]` · `run_job <F1…F10> [--team] [--date] [--week-start] [--simulate-failure (staging)]` · `tsc_check` (readiness checks headless; non-zero exit on red).

### 15.2 Go-live readiness page — `/console/admin/readiness`

Every check is automatic (green / amber / red) with a link to fix it. Ops Admins confirm the defaults here.

| Group | Checks |
|---|---|
| **0 Platform** | HTTPS and HSTS active; security headers present; `check --deploy` clean; `APP_ENV` set; last backup under 26 h; last restore drill under 35 days |
| **1 Install** | Migrations applied; reference data complete; sample data present (amber in staging, **red** in production) |
| **2 My Day** | Manifest and service worker served; VAPID keys set; at least one engineer has push turned on |
| **3 Channels and jobs** | Test email delivered; ops mailbox set; chat adapter tested (if on); worker heartbeat; which jobs are on; jobs that can't be switched on and why |
| **4 People and teams** | At least two Ops Admins with MFA; users without MFA; every engineer has a team and an email; engineers not linked to an account; teams without manager or technical advisor; invalid time zones; Custom work weeks without days; reminder time, channel and minimum staffing set; skills without a minimum |
| **5 Console pages** | Built in: Team Calendar, Skill Matrix, Promotion Readiness (always green) |
| **6 Analytics** | Scope self-test: a sample engineer sees one engineer, a sample manager only their teams |
| **7 Assistant** | Off, or endpoint reachable and tool self-test passed |
| **8 Defaults** | Each decision in section 20 with its current value and **Confirm** (who and when recorded) |
| **9 First live week** | Live counters: F1 drafts today · reminders sent / failed today · logs submitted and approved · leave requests and decisions · last F8 run · quality scores added · last F5 / F6 / F10 runs · failed job runs |
| **10 Production** | Environment label; reference data exported from staging and imported |

### 15.3 What people still do by hand (about 2–3 hours)

| # | Step | Time |
|---|---|---|
| 0 | Get a server, domain, SMTP account, backup bucket (and optionally a chat bot and an LLM endpoint) | 30–60 min |
| 1 | Copy `compose.yaml`, `Caddyfile` and `.env`; `make deploy`; `make bootstrap`; open the invitation; register a passkey | 20 min |
| 2 | Channels: send a test email, turn on push on your device, set the ops mailbox (and test chat) | 10 min |
| 3 | Teams and people: check the two teams (manager, technical advisor, IANA time zone, office, work week, custom days, reminder time, channel, minimum staffing); import engineers (CSV); invite users with their roles; check skill minimums | 30 min |
| 4 | Schedules: *Fill week from defaults* or import; add public holidays | 15 min |
| 5 | Confirm the defaults (section 20) on the readiness page | 15 min |
| 6 | Switch the jobs on (Jobs page) | 5 min |
| 7 | Optional: the assistant | 15 min |
| 8 | First live week checks (15.4) | 5 min a day |
| 9 | Production: same images; reference data from staging; no sample data | 30 min |

### 15.4 First live week checks (each is also an automated test, section 17)

1. **Day 1, 07:00 team time:** each scheduled engineer with an account has a Draft for today and sees it in My Day.
2. **Reminder time:** engineers who haven't submitted get N1; *Log now* opens Log my day for today; the reminder log has a row per message.
3. **Day 1:** an engineer submits; a reviewer approves one day and returns another with a comment; the engineer fixes and resubmits.
4. **Leave:** a test request reaches the approver within a minute; after approval those days show on the schedule with source *Leave approval*.
5. **Schedule:** *Publish week* for a team — every engineer of the team gets N7.
6. **Quality scores:** add one in the console — it appears at once in the engineer's My scorecard (CSAT, quality).
7. **First working day of the next week:** 06:00 snapshots written, 08:00 digest received, 09:00 private alert (if anyone matches).
8. **Analytics:** an engineer sees only their own data; a manager only their teams.
9. **Failure path:** `run_job F2 --simulate-failure` in staging emails the ops mailbox with a link to the run.
10. **Backups:** last backup under 26 hours; a restore drill done in staging.

### 15.5 Only a live run can confirm

Email deliverability (SPF, DKIM, DMARC alignment; spam folders) · web push on each platform (iOS needs the installed PWA) · chat bot permissions (if used) · certificate issuance and renewal (DNS and ports) · company network or firewall rules on users' devices · LLM latency (if used).

---

## 16. Reference data and sample data

### 16.1 Reference data (created by `tsc_bootstrap`, editable afterwards)

**Support teams**

| Team | Office | Time zone | Work week | Std hours | Reminder | Escalate after | Channel | Min staffing |
|---|---|---|---|---|---|---|---|---|
| Exchange Online – Cairo A | Cairo | Africa/Cairo | Sunday–Thursday | 8 | 15:30 | 2 days | Push + Email | 3 |
| Exchange Hybrid – EMEA | Dublin | Europe/Dublin | Monday–Friday | 8 | 16:00 | 2 days | Push | 3 |

**Workloads (6):** Exchange Online · Exchange Server (on-premises) · Hybrid & Migration · Mail Flow & Protection · Outlook & Clients · Compliance & Security.
**Skill areas (8):** the six workloads + Tools & Automation · Professional skills.

**Work categories** (sort order = row order)

| Category | Group | Productive | Available | Case # | Training | Mentorship | Escalation | Colour |
|---|---|---|---|---|---|---|---|---|
| Case work (troubleshooting & customer contact) | Case work | ✓ | ✓ | ✓ | | | | #0F6CBD |
| Case collaboration / swarming | Case work | ✓ | ✓ | | | | | #2886DE |
| Escalation & incident handling | Case work | ✓ | ✓ | ✓ | | | ✓ | #8764B8 |
| Knowledge & content (KB, wiki) | Non-case | ✓ | ✓ | | | | | #038387 |
| Projects & initiatives | Non-case | ✓ | ✓ | | | | | #498205 |
| Mentoring & coaching | Enablement | | ✓ | | | ✓ | | #C239B3 |
| Training & readiness | Enablement | | ✓ | | ✓ | | | #CA5010 |
| Meetings | Shrinkage | | ✓ | | | | | #8A8886 |
| Admin & tooling | Shrinkage | | ✓ | | | | | #605E5C |
| Leave / OOF / holiday | Leave | | | | | | | #A4262C |

**Skills (16)** — name · area · critical · minimum proficient engineers

| Skill | Area | Critical | Min |
|---|---|---|---|
| Mail flow & connectors | Mail Flow & Protection | ✓ | 3 |
| Exchange Online Protection & Defender for Office 365 | Mail Flow & Protection | ✓ | 3 |
| Hybrid configuration (HCW, free/busy, OAuth) | Hybrid & Migration | ✓ | 3 |
| Mailbox migration (MRS, cutover, cross-tenant) | Hybrid & Migration | | 2 |
| Exchange Server 2016/2019 administration | Exchange Server (on-premises) | ✓ | 2 |
| Autodiscover & Outlook connectivity | Outlook & Clients | ✓ | 3 |
| Outlook clients (classic, new Outlook, OWA) | Outlook & Clients | | 2 |
| Mobile & ActiveSync | Outlook & Clients | | 2 |
| Calendaring & resource mailboxes | Exchange Online | | 2 |
| Shared, group & public folder mailboxes | Exchange Online | | 2 |
| Authentication & permissions (modern auth, RBAC) | Exchange Online | ✓ | 3 |
| Retention, holds & eDiscovery | Compliance & Security | | 2 |
| PowerShell & Graph automation | Tools & Automation | | 2 |
| Log & trace analysis (message trace, HAR, Fiddler) | Tools & Automation | | 2 |
| Customer communication & expectation setting | Professional skills | ✓ | 4 |
| Escalation & incident management | Professional skills | | 2 |

(These are the support domain's skills — data, not product dependencies. Admins can rename or replace them.)

**Job roles (8):** Associate Support Engineer · Support Engineer · Senior Support Engineer · Escalation Engineer · Principal Engineer · Technical Advisor (lead) · Team Lead (lead) · Manager (lead).
**Shifts (7):** Morning 07:00–15:00 · Day 09:00–17:00 · Evening 14:00–22:00 · Night 22:00–06:00 · Flexible · Weekend on-call · Off.
**Certification tracks (7):** Azure · Microsoft 365 · Security · Power Platform · Dynamics 365 · Networking · Other (the engineers' certification domain, editable).
**Public holiday:** Armed Forces Day · 6 Oct 2026 · Cairo · full day.

**Team KPI targets** (one set per team, scope Team, effective from 1 Jul 2026; illustrative — calibrate after a baseline)

| KPI | Target | Amber | Red | Direction |
|---|---|---|---|---|
| Utilization % | 75 | 70 | 60 | Higher is better |
| Cases resolved per week | 8 | 6 | 4 | Higher is better |
| Open backlog | 12 | 15 | 20 | Lower is better |
| Logging compliance % | 100 | 95 | 85 | Higher is better |
| Training hours per month | 8 | 6 | 4 | Higher is better |
| Escalation rate % | 10 | 12 | 15 | Lower is better |
| CSAT % | 85 | 80 | 75 | Higher is better |
| Quality audit score % | 90 | 85 | 80 | Higher is better |

**Role (career level) targets** (scope Role, no team)

| Job role | KPI | Target | Amber | Red | Direction |
|---|---|---|---|---|---|
| Associate Support Engineer | Cases resolved per week | 10 | 8 | 6 | Higher |
| Associate Support Engineer | Average handle time (h) | 2.5 | 3 | 4 | Lower |
| Support Engineer | First contact resolution % | 70 | 60 | 50 | Higher |
| Support Engineer | CSAT % | 88 | 85 | 80 | Higher |
| Senior Support Engineer | Mentorship hours per month | 6 | 4 | 2 | Higher |
| Escalation Engineer | Mentorship hours per month | 6 | 4 | 2 | Higher |
| Principal Engineer | Mentorship hours per month | 8 | 6 | 4 | Higher |

**Career ladder** (mandatory items count toward readiness)

| To reach | Requirement | Evidence type | Mandatory | Accepted exam codes |
|---|---|---|---|---|
| L1 | Azure Fundamentals certification | Certification | Yes | AZ-900 |
| L1 | Microsoft 365 Fundamentals certification | Certification | Yes | AB-900, MS-900 |
| L2 | Associate certification | Certification | Yes | AZ-104, AB-650, SC-300, MD-102, MS-700, SC-200, MS-102 |
| L2 | Two quarters meeting the L1 KPIs | KPI record | Yes | – |
| L2 | Case study presented to the panel | Case study | Yes | – |
| L2 | Proof of mentoring | Mentoring | Yes | – |
| L2 | Technical Defence Panel | Panel defence | No | – |
| L3 | Associate certification | Certification | Yes | as for L2 |
| L3 | Expert certification | Certification | Yes | AZ-305, SC-100, CCIE |
| L3 | Two quarters meeting the L2 KPIs | KPI record | Yes | – |
| L3 | Case study presented to the panel | Case study | Yes | – |
| L3 | Proof of mentoring | Mentoring | Yes | – |
| L3 | Knowledge articles and training | Knowledge article | No | – |
| L3 | Technical Defence Panel | Panel defence | No | – |

### 16.2 Sample data (fictional, `@example.com`, generated relative to the day you run it)

Deterministic: a pseudo-random generator seeded from the engineer's name and the date, so tests with a frozen date always get the same data. No customer names anywhere.

| Engineer | Team | Job role | Default shift | Work mode | Primary queue | Months since start |
|---|---|---|---|---|---|---|
| Mariam Adel | Cairo A | Senior Support Engineer (Team Lead of Cairo A for testing reviews; Team Manager role) | Day | Hybrid | Exchange Online | 78 |
| Omar Farouk | Cairo A | Support Engineer | Morning | Hybrid | Mail Flow & Protection | 26 |
| Youssef Samir | Cairo A | Associate Support Engineer | Evening | Office | Outlook & Clients | 19 |
| Nour Hassan | Cairo A | Escalation Engineer | Day | Office | Exchange Online | 107 |
| Karim Mostafa | Cairo A | Support Engineer | Day | Office | Compliance & Security | 10 |
| Sara Novak | EMEA | Senior Support Engineer | Day | Hybrid | Hybrid & Migration | 89 |
| Liam Byrne | EMEA | Support Engineer | Day | Remote | Exchange Server (on-premises) | 37 |
| Ana Ribeiro | EMEA | Support Engineer | Morning | Hybrid | Hybrid & Migration | 30 |
| Jonas Weber | EMEA | Escalation Engineer | Day | Office | Exchange Server (on-premises) | 121 |
| Priya Nair | EMEA | Support Engineer | Evening | Hybrid | Mail Flow & Protection | 16 |

- **Schedule:** 5 weeks back to 3 weeks ahead; approved, pending and rejected leave; the Cairo holiday.
- **Daily logs and time entries** up to today. Hours per log, rounded to quarter hours (category by sort order: min–max hours, chance): 1: 3.5–6 (always) · 2: 0–1 (45 %) · 3: 0–1.5 (30 %) · 4: 0–0.5 (25 %) · 5: 0–1 (30 %) · 6: 0–0.5 (45 %) · 7: 0–1.5 (35 %) · 8: 0.5–1.5 (always) · 9: 0.25–0.75 (always). Each logged day has some cases resolved on first contact.
- **Stories:** Mariam — previous working day missing and one returned day; Karim — the last 2 working days missing; Omar — 1 missed day; today is a Draft for scheduled engineers.
- **Skills:** ratings for everyone with exactly one expert in *Exchange Server 2016/2019 administration* (Jonas Weber) and *Authentication & permissions* (Nour Hassan) — the two single points of failure; some skills below minimum; some ratings waiting for validation.
- **Quality scores:** three months per engineer (CSAT, responses, quality audit, audits; source *Survey import*).
- **Career:** career levels consistent with job roles, depth areas, certifications (including one retiring exam and one expired), evidence in the current cycle (submitted, accepted, not accepted).
- **Text pools** for highlights, blockers, development actions and evidence (fictional, e.g. *"Resolved a long-running free/busy issue in a hybrid set-up"*, *"Waiting on the product group for a fix"*, *"Shadow the SME on two cases this month"*).
- `--me-as-engineer`: the admin gets an engineer row (Technical Advisor, Cairo A) with the last 10 working days logged and today as Draft, and is manager and technical advisor of both teams, so approvals and digests reach them during the pilot.

---

## 17. Testing and acceptance

| Layer | What | Bar |
|---|---|---|
| Rules engine | Unit + property tests (hypothesis) | 100 % branch coverage |
| Services and views | Integration tests with factories | ≥ 90 % line coverage on services; ≥ 85 % overall |
| Permissions | Generated matrix | Every URL × role × object scope |
| Jobs | Simulations with frozen clocks | Every job, every team calendar |
| End-to-end | Selenium + headless Firefox | Scenarios in 17.6 |
| Security | Headers, CSP, CSRF, rate limits, ZAP baseline | No High / Medium |
| Accessibility | WCAG 2.2 AA checks; Nu HTML Checker on key pages | No errors |
| Performance | 200 engineers × 1 year of data | Budgets in 17.8 |

### 17.1 Golden KPI tests (proves non-negotiable 3)

Fixture: the sample generator with a fixed seed and a frozen "today" (Thursday 29 Oct 2026), plus a **Custom Tuesday–Saturday team** with email-only reminders. Expected values for at least 7 team-weeks (all 19 snapshot values, level KPIs included) live in `tests/golden/*.json`. For each engineer-week, assert that **My scorecard**, the **F5 snapshot**, **analytics P2 / P8** and (for the current week) the assistant's **my_week** give identical numbers and statuses.

**Negative controls** — each MUST make the golden suite fail when injected: a Draft day counted · a Returned day counted · a level KPI left out of the overall status · a holiday counted as due · target precedence reversed (team before engineer) · another engineer's quality score used · today counted before it's submitted.

### 17.2 Property and calendar tests

- 0 ≤ compliance ≤ 100; utilization blank ⇔ capacity 0; FCR and handle time blank ⇔ resolved 0; status is monotonic in the value; overall = worst status; the monthly pro-rate factor of a fully due month is 1.
- Work-week masks, Custom with no days → Sunday–Thursday, schedule row wins, holiday office match ignores case and spaces, start and leaving dates, week starts, daylight-saving changes: Europe/Dublin on Sunday 25 Oct 2026 (01:00 UTC) and Africa/Cairo at local midnight ending Thursday 29 Oct 2026 (clocks go back to 23:00) — the golden "today", so jobs around 23:00–24:00 Cairo time MUST still run exactly once.

### 17.3 Permission matrix

Discover every URL pattern (pages, HTMX partials, exports, API). For each role (Engineer, Team Manager, Ops Admin, Leadership Viewer, user without an engineer row, anonymous) against own / same-team / other-team objects, assert the expected 200 / 302 / 403 / 404. Also: self-review refused everywhere; leave reasons masked in HTML, CSV, analytics, API and assistant; coaching notes hidden until shared; an engineer's crafted POST can't set validated levels, evidence status or another engineer's data.

### 17.4 Job simulations (time-machine)

Teams: Cairo A (Africa/Cairo, Sunday–Thursday), EMEA (Europe/Dublin, Monday–Friday, across the end of summer time on 25 Oct 2026), and the Custom Tuesday–Saturday team.
- **F1:** drafts at 07:00 only for scheduled engineers with accounts; none on public holidays; idempotent across repeated ticks and two workers.
- **F2:** not before the reminder time, exactly once per day, nothing for submitted days or holidays; push failure → email, logged as *Email*.
- **F3:** escalation threshold; one email per team; technical advisor in Cc.
- **F4:** on the last working day (Thursday / Friday / Saturday). **F5:** on the first working day (Sunday / Monday / Tuesday), values equal the golden files, a re-run updates rows.
- **F6:** waits for F5; *No scorecards for last week yet* path. **F8:** one message per engineer for the requested week.
- **F7:** approve, reject, engineer cancels, expiry after 14 days then decided in the console, no approver, training leave stays a working day, a Monday-to-Sunday request in the Tuesday–Saturday team counts 5 working days, two reviewers deciding at once.
- **F9:** quarter-month dates; manager mail on the first working day between the 10th and 16th. **F10:** each rule with multi-week histories, and no email when nobody matches.
- **Failure path:** a forced exception marks the run failed and emails the ops mailbox with the run link.

### 17.5 Security tests

Security headers and CSP (no `unsafe-inline` / `unsafe-eval` in `script-src`) on every page; CSRF enforced on every unsafe route; sign-in throttling; MFA required before any data; idle and absolute session timeouts; re-authentication on sensitive actions; open-redirect attempts refused; CSV formula injection neutralised; upload size and type limits; `check --deploy` clean; ZAP baseline against the running stack.

### 17.6 End-to-end scenarios (the first live week, automated)

1. Invite → accept → register TOTP → sign in → land on My day.
2. F1 draft visible → engineer logs counters and hours with two case lines → over-16 h blocked → submits.
3. Reviewer returns with a comment → engineer sees it, fixes, resubmits → reviewer approves → day read-only for the engineer.
4. Leave request → approver notified → approve → schedule shows *Leave approval*; colleague sees *Away*.
5. *Publish week* → every engineer of the team has N7.
6. Quality score added in the console → visible in the engineer's My scorecard at once.
7. Skill self-assessment → reviewer validates → coverage and single points of failure update.
8. Analytics: an engineer can't open P1 or another engineer's P2; a manager sees only their teams.
9. Promotion: engineer adds evidence → reviewer accepts → readiness rises; panel pack created, not shared.
10. Assistant (if enabled): preview → Save as draft → refuses a submitted day.

### 17.7 Accessibility

WCAG 2.2 AA: keyboard access everywhere (grids and calendars included), visible focus, labelled inputs, error messages linked to fields, colour never the only signal (status chips have text; heat-map cells show the number), `aria-live` for toasts, a table alternative for every chart, contrast ≥ 4.5:1 for text.

### 17.8 Performance budgets

With 200 engineers and a year of data: My day < 500 ms and Log submit < 800 ms server time; P1 < 1.5 s (p95); F5 for all engineers < 60 s; the tick < 2 s.

### 17.9 Release acceptance (v1.0)

All suites above pass in CI; every row of section 19 is ✓ with a test reference; the readiness page is green in staging; a restore drill has been done; the documents in Appendix B exist and are current.

---

## 18. Build plan (phases and exit criteria)

Work in small, reviewable commits. Each phase ends with a short report: what was built, test results, decisions taken, open questions.

| Phase | Scope | Exit criteria |
|---|---|---|
| **0 Foundation** | Repository layout (Appendix B), uv, Makefile, Dockerfiles, `compose.yaml` and `compose.dev.yaml`, Caddyfile, settings per environment, security middleware (CSP nonce, headers), design-system base (layout, navigation, components, tokens), allauth invite-only with MFA, roles and policy skeleton, audit and security-event infrastructure, `/healthz` `/readyz`, CI with every scanner, vendored JS with checksums | Sign-in with MFA works; `check --deploy` clean; ZAP baseline clean on the skeleton; `make ci` green |
| **1 Data and configuration** | All models, constraints and migrations; reference data; `tsc_bootstrap` (`--update`), sample data, remove, export / import; console configuration (M10); users and roles; engineers and teams; CSV imports | Bootstrap idempotency and constraint tests; permission tests for configuration pages |
| **2 Rules engine** | Section 6 in full, golden fixtures and expected files | 100 % branch coverage; golden and property tests pass |
| **3 My Day** | Home, Log my day, My scorecard, My leave, My skills, Team schedule, notification centre, my settings, PWA | E2E 1–3 (engineer side) |
| **4 Console** | Team Today, daily logs and record, Review, Engineer 360, Schedule planner, Team Calendar, Leave requests, Skill Matrix, Scorecards / Quality scores / Coaching | Full permission matrix; E2E 3–7 |
| **5 Jobs and notifications** | Tick, F1–F10, channels (in-app, push, email; chat adapter behind a switch), reminder log, approval lifecycle, ops alerts, Jobs page | Job simulation suite (17.4) |
| **6 Analytics** | P1–P8 on the rules engine, filters, CSV export, caching | Cross-surface golden equality; performance budgets |
| **7 Career add-on** | O1, O2 (panel pack), O3 | Readiness tests; E2E 9 |
| **8 Assistant (optional)** | Parser, four tools, LLM adapter, UI, guardrails | Tool and guardrail tests (incl. prompt injection in tool data); E2E 10 |
| **9 Hardening and go-live** | Readiness page, backups and restore drill, monitoring, runbooks, user guides, load test, full security pass, optional PostgreSQL row-level security | Section 17.9 |

---

## 19. Traceability — every Go-Live Checklist task and every v1.1 artefact

### 19.1 Go-Live Checklist (v1.1) → this application

| ID | Checklist task (v1.1) | In this application | Spec | Verified by |
|---|---|---|---|---|
| GL-0 | *Install All.js* creates tables, roles, console, 11 flows, career add-on | One application; `make bootstrap` creates schema, roles, reference data | 3, 15.1 | Bootstrap tests |
| GL-0.1 | Power Platform environment with Dataverse; pilot in dev first | Staging environment from the same images | 14.6 | Readiness group 0 |
| GL-0.2 | Your account is System Administrator / Customizer | First Ops Admin from the bootstrap invitation; superuser only for break-glass | 4.1, 15.1 | E2E 1 |
| GL-0.3 | Licences: Power Apps Premium, premium connectors, Power BI Pro, Copilot Studio | None: open-source stack; costs are the server, SMTP, storage and an optional LLM | 1.2, 2, 14.1 | – |
| GL-0.4 | Shared / service account for the flows; emails from its mailbox | Jobs run as the system; sender `DEFAULT_FROM_EMAIL`; `OPS_MAILBOX` for failures | 11.1, 14.3 | Job tests |
| GL-0.5 | Sample data or not; remove it later | `--sample-data`, `tsc_remove_sample_data`; refused in production | 15.1, 16.2 | Bootstrap tests |
| GL-1.1 | Find the environment URL, open the Web API page, F12, *allow pasting*, paste, answer, wait 10–20 min | `make deploy` + `make bootstrap`, with a summary table | 14.5, 15.1 | Bootstrap tests |
| GL-1.2 | If it stops: the red line names the step; fix and paste again; nothing created twice | Idempotent bootstrap; per-component created / skipped / failed; non-zero exit on failure | 15.1 | Idempotency tests |
| GL-1.3 | Upgrade from v1.0 with `TSC_INSTALL.run({ update: true })` | `make upgrade` / `tsc_bootstrap --update` (migrations + missing reference rows) | 14.5, 15.1 | Migration tests |
| GL-2.1 | Create the **My Day** canvas app (Tablet) in the solution | `/my`, responsive and installable | 7 | E2E 1–4 |
| GL-2.2 | Add 13 tables; data row limit 2000 | No client row limits; server queries with pagination | 3, 8 | Performance tests |
| GL-2.3 | Paste *App Formulas* | Settings + rules engine | 6, 20 | Golden tests |
| GL-2.4 | Paste screens 1–8; add *9 scrGrowth*; replace screen 5 | All My Day screens and My growth built in | 7, 10.1 | E2E |
| GL-2.5 | StartScreen formula so buttons open the right screen | Real routes, e.g. `/my/log?date=…` | 3 | E2E 2 |
| GL-2.6 | Save, test (F5), publish | Release pipeline | 14.5, 18 | `make ci` |
| GL-2.7 | Share the app with engineers and managers | Invitations with roles | 8, 13.2 | E2E 1 |
| GL-2.8 | `TSC_FLOWS.run()` puts the My Day link into reminder buttons | `APP_BASE_URL` builds every link | 14.3 | Template tests |
| GL-2.9 | Studio shows *'Weekday (tsc_weekday)'* | Not applicable | – | – |
| GL-3.1 | Link the Dataverse, Outlook, Teams and Approvals connection references | Channels page: SMTP, web push, optional chat; approvals built in; data is local | 8, 11.3 | Readiness group 3 |
| GL-3.2 | Environment variables: ops mailbox, My Day URL, console URL, Power BI URL | `OPS_MAILBOX`, `APP_BASE_URL` (console and analytics links derived) | 14.3 | Readiness group 3 |
| GL-3.3 | `TSC_FLOWS.turnOn()`; a flow with an unlinked connection stays off and names it | Jobs page switches; a job needing an unconfigured channel can't be switched on and names it | 8 | Job tests |
| GL-4.1 | Security roles TSC Engineer / Team Manager / Ops Admin / Leadership Viewer, also via group teams | App roles at invitation; optional OIDC group → role mapping | 4.1, 13.2 | Permission matrix |
| GL-4.2 | Give roles before engineers start (row ownership; F1 skips people without a role) | Access follows the engineer link; readiness lists engineers without an account | 4.2, 15.2 | Permission matrix |
| GL-4.3 | Engineers: team, email = sign-in, user account, role (career level → level targets), default shift, work mode, primary queue | Engineers page and CSV import; account linked by email when the invitation is accepted | 5.3, 8 | Integration tests |
| GL-4.4 | Teams: manager, technical advisor, time zone (Windows ID), office, work week, custom days, reminder time, channel, minimum staffing | Support team form with IANA picker and validation | 5.2, 8 | Integration tests |
| GL-4.5 | Check skills and minimums; engineers self-rate; F9 each quarter | Skills configuration, My skills, F9 | 7.5, 11.2 | E2E 7, job tests |
| GL-5.1 | Custom pages Team Calendar and Skill Matrix (page designer, YAML paste, navigation) | Built in: M6 and M8 | 8 | E2E 4, 7 |
| GL-5.2 | Promotion Readiness custom page | Built in: O2 | 10.2 | E2E 9 |
| GL-5.3 | Optional: Career level and Depth area on the Engineer form | On the engineer form and Engineer 360 | 5.3, 8 | Integration tests |
| GL-6.1 | Open the PBIP, set DataverseHost, sign in, refresh | Built-in analytics on live data | 9 | Golden tests |
| GL-6.2 | Publish; dataset credentials; scheduled refresh 07:30 / 13:30 | Not needed: live data with "Data as of" | 9 | – |
| GL-6.3 | Row-level security: engineers own rows, managers their teams | Same scopes as the app | 4, 9 | Permission matrix, E2E 8 |
| GL-6.4 | Share through a Power BI app or Viewer access | Roles | 4 | Permission matrix |
| GL-6.5 | Power BI tab on Engineer 360 (embedding setting, report URL, console update) | *Analytics* tab on Engineer 360 (P8) | 8, 9 | E2E 8 |
| GL-6.6 | The weekly digest links to the report | Digest links to `/analytics` | 11.2 | Job tests |
| GL-7.1 | Optional ScoreCard Assistant: log a day from chat as a draft, *what's left this week?*, own KPIs and career readiness, own data only | Optional assistant with six tools; drafts only; own data only; *Away* without reasons | 12 | E2E 10, guardrail tests |
| GL-8.1 | Daily reminder 15:30 team time; card, plus email for *Teams + Email* | Team reminder time and channel (Push / Email / Push + Email / Chat) | 5.2, 11.3 | Job tests |
| GL-8.2 | Catch-up 10:00; manager told after 2 missed working days in the last 7 | F3; team *escalate after* | 11.2 | Job tests |
| GL-8.3 | Work weeks: Cairo A Sunday–Thursday, EMEA Monday–Friday, Custom = ticked days | Seed + calendar rules | 6.1, 16.1 | Calendar tests |
| GL-8.4 | Team KPI targets (8 KPIs, target / amber / red) | Seeded; KPI Targets page | 16.1 | Golden tests |
| GL-8.5 | Level (role) KPI targets; a role target replaces the team target | Seeded; precedence engineer → role → team | 6.4, 16.1 | Golden tests |
| GL-8.6 | CSAT and quality audit: one row per engineer and month; latest of the last 3 months counts | Quality scores; 3-month look-back | 6.3, 8 | Golden tests, E2E 6 |
| GL-8.7 | Manager alerts (F10) thresholds | F10 + settings | 11.2, 20 | Job tests |
| GL-8.8 | Leave approval: manager, technical advisor as backup, expires after 14 days | F7 lifecycle | 11.2, 11.4 | Job tests |
| GL-8.9 | Logging window 7 days back | Setting `BACKFILL_DAYS` | 6.11, 20 | Integration tests |
| GL-8.10 | Engineers who left: counted, shown on Engineer 360, hidden on current-team pages | `left_on` + *Include people who left* switch | 5.3, 9 | Analytics tests |
| GL-8.11 | Career ladder L1 / L2 / L3 | Ladder reference data, editable | 16.1 | Readiness tests |
| GL-9.1 | Day 1, 07:00: Draft for each scheduled engineer, owned by the engineer | F1; the engineer sees it | 11.2 | E2E 2, job tests |
| GL-9.2 | Reminder card; *Log now* opens the Log screen; Reminder Logs | F2 / N1; deep link; reminder log | 11.2, 11.3 | Job tests |
| GL-9.3 | Engineer submits; manager approves or returns in Review | Log my day, Review | 7.2, 8 | E2E 3 |
| GL-9.4 | Test leave → approval in a minute or two → schedule shows *Leave approval* | F7; schedule rows with source *Leave approval* | 6.8, 11.4 | E2E 4 |
| GL-9.5 | Run F8 with the team's exact name; every engineer gets a card | *Publish week* with a team picker | 8 (M5), 11.2 | E2E 5 |
| GL-9.6 | Quality score: owner becomes the engineer within a minute; shows in My scorecard | Visible at once (no ownership step) | 11.2 (F11) | E2E 6 |
| GL-9.7 | Next week: 06:00 scorecards, 08:00 digest, 09:00 private alert | F5, F6, F10 | 11.2 | Job tests |
| GL-9.8 | Power BI refresh succeeds; an engineer sees only their rows | Live analytics; scoping | 9 | E2E 8 |
| GL-9.9 | A failed flow run emails the ops mailbox with a link | Job failure alert with run link | 11.1 | Job tests |
| GL-10.1 | Production: paste the installer again, no sample data, repeat steps 2–8 | Same images; bootstrap without sample data | 14.6, 15.3 | Readiness group 10 |
| GL-10.2 | Export My Day as a package | Not applicable (one image) | – | – |
| GL-10.3 | Managed solution; reference rows are data and don't travel | `tsc_reference export / import` | 14.6, 15.1 | Integration tests |
| GL-10.4 | Don't paste the installer on top of a managed import | Bootstrap never overwrites edited rows; sample data refused in production | 15.1 | Bootstrap tests |
| GL-T | Offline tests: installer, setup + upgrade, console, flows, career, canvas formulas, Power BI checker with fault injection | Bootstrap, migration, permission, job-simulation, readiness, E2E and golden suites with negative controls | 17 | `make ci` |
| GL-L | "Only a live run can confirm" (Teams / Approvals parameters, Teams policies, premium licences, Power BI Desktop, embedding, Power Fx details) | None apply; the new list is in 15.5 | 15.5 | Pilot week |

### 19.2 v1.1 artefacts → this application

| v1.1 | This application |
|---|---|
| **My Day** screens (wireframes C1–C7): My day, Log my day, My scorecard, My schedule & leave, My skills, Team schedule, Skill matrix, Review | `/my`, `/my/log`, `/my/scorecard`, `/my/leave`, `/my/skills`, `/team/schedule`, `/skills/matrix`, `/review` (7, 8) |
| **M1–M10** Team Ops Console (dashboard, 46 views, 15 forms, review buttons, form rules) | `/console` pages, views and record rules (8) |
| **N1–N8** notifications | 11.3 and Appendix A |
| **F1–F10** flows; **F11** owner hand-over | Jobs F1–F10 (11.2); F11 not needed |
| **P1–P8** Power BI pages, 233 measures, RLS | `/analytics` P1–P8 on the rules engine (9) |
| **O1–O3** career add-on; **O4** ScoreCard Assistant | 10; 12 |
| `tsc_team`, `tsc_engineer`, `tsc_workcategory`, `tsc_dailylog`, `tsc_timeentry`, `tsc_schedule`, `tsc_leaverequest`, `tsc_holiday`, `tsc_skill`, `tsc_skillrating`, `tsc_kpitarget`, `tsc_weeklyscorecard`, `tsc_coachingnote`, `tsc_reminderlog`, `tsc_qualityscore`, `tsc_certification`, `tsc_promotionevidence`, `tsc_ladderrequirement`, `systemuser` | `support_team`, `engineer`, `work_category`, `daily_log`, `time_entry`, `schedule_day`, `leave_request`, `public_holiday`, `skill`, `skill_rating`, `kpi_target`, `weekly_scorecard`, `coaching_note`, `reminder_log`, `quality_score`, `certification`, `promotion_evidence`, `ladder_requirement`, `user` (5) |
| Choices *Role*, *Default shift*, *Workload*, *Skill area*, *Certification track* | Reference tables `job_role`, `shift_template`, `workload`, `skill_area`, `cert_track` (editable) |
| Other choices | Enumerations (5.1); *Teams* channel values become *Push* |

---

## 20. Defaults and decisions (all editable without code)

Upper-case names are settings in **Console → Administration → Settings** (stored in `app_setting`), except session values, which are environment variables.

| Decision | Default | Where to change it |
|---|---|---|
| Daily reminder | 15:30 team time; Cairo A Push + Email, EMEA Push | Support team → reminder time, channel |
| Catch-up and escalation | Catch-up 10:00; manager told after **2** working days not submitted in the last 7 | Settings (F3 time); Support team → escalate after |
| Other job times | F1 07:00 · F4 13:00 · F5 06:00 · F6 08:00 · F9 09:00 · F10 09:00 (team time) | Jobs page |
| Work week | Cairo A Sunday–Thursday · EMEA Monday–Friday · Custom = ticked days (none → Sunday–Thursday); weeks start Monday for Monday–Friday teams, else Sunday | Support team |
| Team KPI targets | Section 16.1 | Console → KPI targets (scope Team) |
| Level (role) targets | Section 16.1; a role target replaces the team target for that KPI | KPI targets (scope Role) |
| CSAT and quality audit | One quality score per engineer per month; the latest within 3 months counts | Quality scores; setting `QUALITY_LOOKBACK_MONTHS` |
| Manager alerts (F10) | Utilization below the team's red line 2 weeks running; above 90 % 3 weeks running; backlog above the team's red line; compliance below 85 % | Settings `ALERT_*`; KPI targets |
| Leave approval | Team manager, technical advisor as backup; expires after 14 days | Support team; setting `APPROVAL_EXPIRY_DAYS` |
| Logging window | Engineers log up to **7** days back | `BACKFILL_DAYS` |
| Day limits | Warning above 12 h, blocked above 16 h, quarter-hour steps | `WARN_DAY_HOURS`, `MAX_DAY_HOURS` |
| Leave horizon / review window | 365 days ahead / submitted logs of the last 90 days | `LEAVE_AHEAD_DAYS`, `REVIEW_WINDOW_DAYS` |
| Case number format | `^[A-Za-z0-9-]{6,30}$` | `CASE_NUMBER_PATTERN` |
| Skill coverage | Validated level 3 (Expert) or higher; blank minimum = 2 | `COVERAGE_LEVEL`; Skills |
| Quarterly skills review | First working day of Jan, Apr, Jul, Oct; manager reminder between the 10th and 16th | Jobs page (F9) |
| Your week so far (F4) | Email only | Jobs page |
| Manager digest (F6) | Tables and lists only, no AI-written text | Fixed |
| Engineers who left | Counted in every measure and on Engineer 360; hidden by default on Team Overview, Schedule & Availability, Skill Matrix, Data Quality | Analytics switch per page |
| Career ladder | Section 16.1; MS-102 counts as Associate, not as the L3 Expert certification; Technical Defence Panel shown but not counted | Ladder requirements |
| Panel pack | Coaching note (*Development plan*), not shared until a reviewer ticks *Share* | Fixed default |
| Certification renewals | 90-day window | `RENEWAL_WINDOW_DAYS` |
| Assistant | Off; drafts only; no general knowledge | `ASSISTANT_ENABLED`; fixed rules |
| Sessions and MFA | Idle 60 min, absolute 12 h; MFA for everyone, two factors for Ops Admins | Environment; fixed |
| Retention | Section 13.7 | Settings `RETENTION_*` |

---

## 21. Decisions to confirm, and out of scope

**Defaults chosen here — confirm or change (record the answer in `docs/DECISIONS.md`):**
1. Public holidays are skipped in **every** calculation, not only reminders and leave counting (6.1).
2. Training, mentorship and escalation hours come from category **flags** instead of name matching (6.3).
3. Case categories accept **several case lines** per day (7.2).
4. Hosting provider, region and domain.
5. Chat: none (push + email) by default; Mattermost or Slack direct messages as an option.
6. Sign-in: app accounts with passkeys or TOTP by default; any OIDC provider as an option.
7. Assistant off by default; if on, a self-hosted model is recommended.
8. Ops Admins can read coaching notes (as in v1.1) — or restrict them to team reviewers.
9. Leadership sees *Away* instead of leave reasons.
10. Retention periods and the privacy notice to employees (HR / legal to confirm).
11. Engineers who change team are measured with their current team for past weeks.

**Out of scope for v1** (the design leaves room for them): native mobile apps (the PWA covers phones) · offline logging · several organisations in one deployment · integration with a ticketing system (case counts are typed; the API is ready) · HR or payroll integration · languages other than English (strings are translation-ready; Arabic right-to-left later) · calendar sync beyond `.ics` files · a one-time importer from v1.1 Dataverse exports (possible later with the mapping in 19.2).

---

## Appendix A — Notification templates

Placeholders in `{braces}`. Dates as *Sun 1 Nov*. Links are relative to `APP_BASE_URL`. Every manager-facing email (N2 manager, N4, N5 approver, N6 manager, N8) ends with: *"Use these numbers to start supportive conversations – never as the only basis for performance decisions."* Every email ends with *"Why you get this: you're on {team} in Team ScoreCard · Notification settings"*.

| ID | To | Title / subject | Body | Button → link |
|---|---|---|---|---|
| **N1** | Engineer (push / chat / in-app; email fallback) | Time to log your day | Planned today: {planned} h. {Still open this week: Sun 25 Oct, Mon 26 Oct. \| Everything else this week is done.} | **Log now** → `/my/log?date={today}` |
| **N2** | Engineer | {n} day(s) still to finish | {Mon 26 Oct – not logged · Tue 27 Oct – draft · Wed 28 Oct – returned} | **Open My Day** → `/my` |
| **N2** | Manager (technical advisor in Cc), email | Days not submitted – {team} – {date} | Table: Engineer · Days not submitted in the last 7 days · Dates | **Open the review queue** → `/review?team={id}` |
| **N3** | Engineer, email | Your week so far – week of {week start} | Days submitted {x} of {y} scheduled · Hours logged {h} · Cases resolved {c} ({f} on first contact) · Hours by category (bars) · Still to finish: {days} or *Nothing – well done* | **Open My Day** → `/my` |
| **N4** | Manager (technical advisor in Cc), email | Weekly digest – {team} – week of {date} | 1 Scorecards: Engineer · Utilization · Compliance · Cases resolved · Backlog · First-contact resolution · CSAT · Overall {+ "Short week: {n} working days."} · 2 Next 14 days: approved leave; staffing dips (date, available, minimum) · 3 Skills: coverage gaps; single points of failure · or *"No scorecards for last week yet"* | **Team Today** → `/console` · **Analytics** → `/analytics/overview?team={id}` |
| **N5** | Approver (in-app, push, email) | Leave request: {engineer} – {type} – {from}–{to} ({n} working days) | Per working day: *Sun 1 Nov: 4 → 3 available (minimum 3)* or *⚠ Mon 2 Nov: 3 → 2 available (minimum 3)*. Also away: {names and days}. *This request waits 14 days, then stays open in the console.* | **Review the request** → `/console/leave/{id}` |
| **N5** | Engineer | Leave approved / Leave not approved | {type}, {dates}. {Comment: "…"} | **View my schedule** → `/my/leave` |
| **N6** | Engineer | Time for your quarterly skills check | Rate yourself 0–4 and flag what you want to grow. | **Update my skills** → `/my/skills` |
| **N6** | Manager, email | Skill ratings waiting for validation – {team} | Table: Engineer · Skill · Self level · Last assessed | **Open the Skill Matrix** → `/skills/matrix?team={id}&mode=pending` |
| **N7** | Engineer | Your schedule for the week of {date} | One line per day: *Sun 1 Nov – Office · 09:00–17:00 · 8 h* · *Fri 6 Nov – Weekend / Off* | **View my schedule** → `/my/leave` |
| **N8** | Manager only, email | **Private** – check-in suggestions – {team} | Per engineer: name and reasons (e.g. *Utilization below 60 % two weeks running: 52.3 %, 55.0 %*). *Ideas for the conversation: ask how the week felt, look at the hours by category together, check for hidden work (swarming, training, meetings) and agree one small next step.* *This note is private to you.* | **Engineer 360** → `/console/engineers/{id}` |
| Ops | `OPS_MAILBOX` | Team ScoreCard job failed: {code} {name} – {team} – {date} | Error ID {id}. No personal data. | **Open the run** → `/console/admin/jobs/runs/{id}` |
| Invite | Invitee | You're invited to Team ScoreCard | {inviter} invited you as {roles}. The link works once and expires in 72 hours. If you didn't expect this, ignore this email. | **Accept the invitation** |
| Talk | Team manager | {engineer} would like a career talk | Sent from My growth. | **Open Engineer 360** |

## Appendix B — Repository layout and documents to produce

```text
teamscorecard/
├── SPEC.md                 this file
├── AGENTS.md               kickoff prompt + "read SPEC.md first"
├── README.md               what it is, quick start (dev), links to docs
├── Makefile  pyproject.toml  uv.lock  Dockerfile  compose.yaml  compose.dev.yaml  Caddyfile  .env.example
├── src/teamscorecard/
│   ├── core/ accounts/ org/ rules/ daylog/ schedule/ skills/ scorecards/ career/
│   ├── notify/ jobs/ analytics/ myday/ console/ assistant/ api/ setup/
│   ├── templates/          base layout, components, pages, email templates (HTML + text)
│   └── static/             css/ (tokens, components) · js/ (no inline scripts) · vendor/ + CHECKSUMS · icons/
├── tests/
│   ├── unit/ integration/ permissions/ jobs/ golden/ e2e/ security/
│   └── conftest.py         factories, frozen clocks, sample-data fixture
├── docs/
│   ├── DECISIONS.md        every choice the spec left open, with date and reason
│   ├── SECURITY.md         threat model, ASVS L2 evidence, how to report a vulnerability
│   ├── PRIVACY.md          data collected, purpose, who sees what, retention, assistant data flow
│   ├── OPERATIONS.md       deploy, upgrade, rollback, backup / restore, secrets rotation, runbooks
│   ├── GO-LIVE.md          the checklist of section 15 for operators
│   ├── ADMIN-GUIDE.md      teams, people, roles, targets, ladder, channels, jobs, imports
│   ├── MANAGER-GUIDE.md    review, leave, schedule, skills, scorecards, coaching, promotion
│   ├── ENGINEER-GUIDE.md   log my day, scorecard, leave, skills, growth, notifications, assistant
│   ├── THIRD-PARTY.md      every dependency with version and licence
│   └── CHANGELOG.md
└── ci/                     example pipelines (GitLab CI, Forgejo Actions, Woodpecker) that all call `make ci`
```

## Appendix C — Design tokens and UI conventions

**Colours** (kept from the v1.1 palette so the look stays familiar):

| Token | Hex | Use |
|---|---|---|
| brand / brand-dark / brand-soft | #0F6CBD / #0C3B5E / #E8F1FB | Primary actions, header, selection |
| bg / card / border | #F5F6F8 / #FFFFFF / #D6DBE1 | Surfaces |
| text / muted / neutral-bg | #1B1F24 / #55606E / #EEF1F4 | Text |
| good / good-bg | #0B6A35 / #DFF3E6 | **On track** |
| warn / warn-bg | #7A4A00 / #FFF0D1 | **Watch**, pending leave |
| bad / bad-bg | #A4262C / #FDE7E9 | **Needs support**, approved leave on the calendar, blocking errors |
| remote / remote-bg | #0B4F8A / #E1EDFB | Remote days |
| training / training-bg | #5B2A86 / #EFE6FB | Training days, public holidays on the leave calendar |
| skill L0 · L1 · L2 · L3 · L4 | #F1F3F5 · #DCEBFA · #A9CDF2 · #2A72B8 · #0B4A86 | Heat map (white text on L3 and L4) |
| chart series | #0F6CBD #0C3B5E #2A72B8 #0B6A35 #7A4A00 #5B2A86 #0B5C5C #8A3A0F #A4262C #55606E #A9CDF2 #0B4F8A | Charts; categories use their own colour |

**Conventions.** System font stack; tabular numbers in tables and tiles; 16 px base on phones, 14 px in console tables. Status is always text plus colour (never colour alone). Dark mode through `prefers-color-scheme` with tokens that keep 4.5:1 contrast. Components: app shell and navigation, chips, status badge, KPI tile with bullet bar, − / + stepper, hours row and case line, month calendar, schedule grid, heat-map cell, sortable table with sticky header, filter bar, side panel, confirmation dialog, toast (`aria-live`), empty and error states, loading skeletons. Language is plain and supportive: *Needs support*, never *poor performance*.

