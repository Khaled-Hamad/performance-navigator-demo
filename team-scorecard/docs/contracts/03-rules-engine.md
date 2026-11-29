# Team ScoreCard build spec — Rules engine: calendar, due days, KPIs, targets, status, leave, staffing, skills, readiness, validation (section 6)

> Part of the Team ScoreCard full-stack build spec v1.0 (30 Oct 2026). Section numbers match `assets/SPEC.md`. Non-negotiables (section 1.2) and security (section 13) override everything.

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
