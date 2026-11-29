# Team ScoreCard build spec — Security requirements, ASVS L2 (section 13)

> Part of the Team ScoreCard full-stack build spec v1.0 (30 Oct 2026). Section numbers match `assets/SPEC.md`. Non-negotiables (section 1.2) and security (section 13) override everything.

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
