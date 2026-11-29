# Team ScoreCard build spec — Testing, build plan, traceability, defaults and open decisions (sections 17–21)

> Part of the Team ScoreCard full-stack build spec v1.0 (30 Oct 2026). Section numbers match `assets/SPEC.md`. Non-negotiables (section 1.2) and security (section 13) override everything.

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
