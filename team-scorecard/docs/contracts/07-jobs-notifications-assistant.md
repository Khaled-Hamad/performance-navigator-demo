# Team ScoreCard build spec — Jobs F1–F10, channels, approvals, assistant O4 and notification templates (sections 11–12, Appendix A)

> Part of the Team ScoreCard full-stack build spec v1.0 (30 Oct 2026). Section numbers match `assets/SPEC.md`. Non-negotiables (section 1.2) and security (section 13) override everything.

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
