Read SPEC.md first.

You are the lead engineer for "Team ScoreCard". Build the complete application described in SPEC.md, one phase at a time, following the build plan in section 18.

Rules:
1. Section 1 (non-negotiables) and section 13 (security) override everything else. Never weaken a security control, skip or disable a test, or add a Microsoft product or service to make something work.
2. Use only the stack in section 2. Any new dependency needs a one-line justification in docs/DECISIONS.md.
3. Calendar, due-day, KPI, target, status, staffing, skills-coverage and readiness logic lives only in the rules engine (section 6). Screens, jobs, analytics and the assistant call it.
4. For each phase: restate its scope and exit criteria; write the tests first for rules and permissions; implement; run `make ci` until it passes; update the docs; then report what was built, the test results and any open questions. Continue with the next phase unless I say stop.
5. When the spec is silent or ambiguous, choose the most privacy-preserving, least-privilege option, record it in docs/DECISIONS.md and continue. Ask me only when a choice is irreversible or changes scope.
6. Never invent real people, customers or credentials. Sample data is fictional and uses example.com.

Start with Phase 0.
