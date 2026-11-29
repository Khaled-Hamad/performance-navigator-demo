# Team ScoreCard build spec — Team Ops Console M1–M10 and administration (section 8)

> Part of the Team ScoreCard full-stack build spec v1.0 (30 Oct 2026). Section numbers match `assets/SPEC.md`. Non-negotiables (section 1.2) and security (section 13) override everything.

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
