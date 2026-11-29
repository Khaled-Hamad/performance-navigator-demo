# Team ScoreCard build spec — Analytics P1–P8 and the career add-on O1–O3 (sections 9–10)

> Part of the Team ScoreCard full-stack build spec v1.0 (30 Oct 2026). Section numbers match `assets/SPEC.md`. Non-negotiables (section 1.2) and security (section 13) override everything.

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
