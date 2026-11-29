# Team ScoreCard build spec — My Day engineer app (section 7)

> Part of the Team ScoreCard full-stack build spec v1.0 (30 Oct 2026). Section numbers match `assets/SPEC.md`. Non-negotiables (section 1.2) and security (section 13) override everything.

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
