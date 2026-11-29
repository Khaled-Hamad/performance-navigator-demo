# Team ScoreCard build spec — Roles, access, privacy and the data model (sections 4–5)

> Part of the Team ScoreCard full-stack build spec v1.0 (30 Oct 2026). Section numbers match `assets/SPEC.md`. Non-negotiables (section 1.2) and security (section 13) override everything.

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
