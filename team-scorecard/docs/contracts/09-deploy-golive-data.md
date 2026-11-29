# Team ScoreCard build spec — Deployment, operations, bootstrap, go-live and seed data (sections 14–16)

> Part of the Team ScoreCard full-stack build spec v1.0 (30 Oct 2026). Section numbers match `assets/SPEC.md`. Non-negotiables (section 1.2) and security (section 13) override everything.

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
