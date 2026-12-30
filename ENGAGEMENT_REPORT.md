# CivicTrace | Local engagement release

**Team TechForge · INCURSION 2027 · Glass Wall GW-3**

[Inspect locally](http://127.0.0.1:8031/login) · [Setup and release guide](docs/engagement.md) · [API](docs/api.md)

## Scope and checkpoint

The starting working tree was clean at 8832bb5. The original release is preserved on checkpoint/pre-engagement-8832bb5. The working branch is feature/civic-engagement. The implementation order was account and delivery services, workflow integration, reports and UI, then isolated database and browser checks. Changes are local. No GitHub push, Render release, Neon access, paid service, live secrets or external email delivery was used for this update.

The preview uses .tools/engagement-preview.db with synthetic records. Use port 8031 for the new API. The original SQLite data and earlier preview database were left separate. Do not use the older server on 8027 for testing this revision.

## Working locally

- Login has a recovery link and reset screen with password visibility controls, length rules, strength guidance and matching. The generic recovery request, single-use token, 15-minute expiry, Argon2 replacement and session revocation are implemented. Delivery is disabled here.
- New optional verification uses pending registrations, six digit boxes, paste and keyboard support, a masked address, resend countdown, a 10-minute challenge and a five-attempt limit. A new account is activated only after successful verification in mandatory mode. Existing identities retain their access and are not relabelled verified.
- A welcome notice and one welcome mail event accompany activation. The outbox supports security, registration, assignment, transfer, progress, deadline, escalation, evidence review, dispute, reopening, resolution, closure and feedback events. Admin registration summaries are grouped by UTC day unless individual mode is selected. A single routed event combines registration and initial assignment. Updates use the actual case and authorized role at dispatch.
- The bell opens recent notifications. The centre supports categories, unread counts, read actions, pagination and periodic refresh. Settings stores per-user optional email preferences. Security messages and in-app notifications are independent.
- Assigned officers can publish progress updates. Internal notes are excluded from citizen history, outbound updates and reports. The timeline and tracker distinguish recorded workflow milestones from measured physical work, missed deadlines, disputes, transfers, reopening and supervisor closure. Missing events have no invented dates.
- Acknowledgements and final reports are generated on demand. Historical acknowledgement fields use the original deadline and initial assignment where available. Current department and category names are used when names have been edited. Final reports include attempts, public timeline, SLA, evidence and rating. Only the review author sees the private written comment. No QR codes are included.
- The comparison viewer supports multiple photographs and attempts, slider, side-by-side, zoom, fullscreen, keyboard controls and warnings. Different aspect ratios can trigger side-by-side display. Angles and location cannot be validated from the slider. An upload time absent on old records stays unknown.
- The existing Pune homepage, Turnstile, offline validation, TraceClock, ProofGate, CivicLens and role dashboards remain in place. New controls have Marathi and Hindi strings. Email templates and PDF headings are in English. Case text in all three languages is supported. Some inherited staff strings and dynamically generated messages remain in English.

## Schema and dependencies

Run Alembic upgrade head with the intended private configuration. Revision 0003_engagement follows 0002. PostgreSQL gets additive columns and a relaxed foreign-key nullability constraint. Alembic batch mode on SQLite copies the notification table while keeping existing rows to allow account notices. No existing accounts are rewritten as verified. No destructive downgrade is provided.

- users adds session_version (default 0), verified_at and email_preferences.
- notifications adds category and tone. complaint_id may be null for account events. Existing (user_id, event_key) uniqueness is retained.
- evidence_records adds nullable uploaded_at.
- account_challenges stores an opaque random ID, email, challenge digest, timestamps, attempts, used state and pending registration credentials as an Argon2 hash. No raw code or reset link is stored.
- email_outbox stores a unique event key, recipient ID or challenge reference, delivery state, priority, attempt count, timestamps and small event context. Existing rate_limits supplies daily accounting and persistent cooldowns.
- New runtime dependencies are fpdf2 2.8.5 and uharfbuzz 0.52.0. Fonts are [Noto Sans and Noto Sans Devanagari](https://github.com/notofonts/noto-fonts/tree/main/hinted/ttf), bundled with the SIL Open Font License. HTTPX was already installed. No new frontend dependency, worker service or runtime model download is required.

## Configuration and approval

The new variables are EMAIL_ENABLED, EMAIL_VERIFICATION_ENABLED, BREVO_API_KEY, BREVO_SENDER_EMAIL, BREVO_SENDER_NAME, EMAIL_REPLY_TO, APP_BASE_URL, EMAIL_DAILY_LIMIT and ADMIN_EMAIL_MODE. The existing SECRET_KEY is required for real delivery. Keep both new flags at 0 until the separate inbox and verification gates in the [operator instructions](docs/engagement.md) are met. Email verification must remain off until actual delivery has been validated.

The integration uses the [Brevo transactional API](https://developers.brevo.com/reference/send-transac-email) over HTTPS. It defaults to the [300-email free allowance](https://help.brevo.com/hc/en-us/articles/208580669-FAQs-What-are-the-limits-of-the-Free-plan) with a conservative attempt budget and reserved capacity for security messages. No SMTP connection or custom domain purchase is required by the app. Brevo approval and permitted sender identity depend on the account.

## Test results

### Publication preflight after 921de82

Do not release 921de82 alone. A local rehearsal with delivery enabled and HTTP mocked showed that the PostgreSQL quota counter advanced, but the previous INSERT rowcount check incorrectly deferred both messages. The follow-up uses the explicit counter returned by the conditional upsert. The PostgreSQL rehearsal passed after the fix, including insert, increment and rejection at the limit. CI now exercises this driver path. All 34 backend tests passed after the fix, including reserved capacity for security messages. The clean frontend archive built and its three tests passed.

With production and both demo flags enabled, OTP disabled and dummy sender credentials, the rehearsal upgraded a populated disposable PostgreSQL 17 database from main at 8832bb5. All original fields compared equal immediately after migration across 24 users, 109 complaints, 144 evidence records including bytes, 36 feedback records, 637 audit events, 90 resolutions, 190 notifications, nine departments and nine categories. Two subsequent bootstraps, cold-start deadline sweeps and a normal deadline read generated zero historical mail, including for a deliberately overdue case. New registration, assignment to an existing citizen's complaint and password recovery reached the fake provider. No .test mailbox received a request.

The actual Render settings, private sender credentials, Neon data, container build and real inbox remain unverified. Save-only environment settings take effect on the next deployment. Enabling delivery allows new activity to trigger real emails immediately. Preserve the production secret, database URL, role passwords and deployment flags. Keep mandatory verification disabled pending a successful authorized inbox check and separate approval.

### Earlier local implementation checks

| Check | Result |
|---|---|
| Backend | 33 pytest cases passed on isolated SQLite. Includes all 25 previous cases. |
| Frontend | 3 Vitest cases passed. TypeScript and production Vite build succeeded. |
| Browser | 10 Playwright Chromium tests passed on local PostgreSQL 17 over TLS. The original six and four new scenarios passed. All four new scenarios also passed in a separate SQLite run. Five widths and light and dark layouts were included. |
| Database | Local SQLite and disposable PostgreSQL schema checks showed no pending model differences. PostgreSQL upgraded from 0002 to 0003, preserved a sentinel password, bootstrapped twice, retained evidence and verified complaints after restart, and shut down. |
| PDF | Authorized and unauthorized downloads, open-case rejection, citizen and supervisor reports tested. Inspected rendered A4 pages with Devanagari, English, long text and evidence using Poppler. |
| Delivery | Mocked HTTPX only. Reset success and failure, session revocation, expiry, OTP attempts, resend, deduplication, queue wake-up after commit, timeout, daily limit, authorized recipients and optional enqueue failure tested. The browser registration challenge and successful OTP response were simulated. No live mailbox or provider acceptance tested. |
| Docker | Docker, Podman and WSL unavailable. Runtime dependencies resolved in a Linux x86-64 Python 3.12 wheel dry run. Dockerfile checks the model and report renderer during future builds. No image was built or run. |

The first browser runs exposed a five-second cold-classifier wait and ambiguous selectors for settings and the photograph picker. Tests now wait up to 30 seconds for the first category result, target the actual button and identify the attempt combobox. The final PostgreSQL suite passed without skips. The local harness measured a 324 MiB Windows process peak, not a hosted memory guarantee. Two existing dependency warnings concerned Starlette/AnyIO and scikit-learn/SciPy. The bundled Windows pyreadline3 console emitted an ignored handle error on process teardown after pytest passed.

## Security review and remaining work

Recovery uses a trusted APP_BASE_URL, a fragment removed from the landing page, no-referrer policy, fixed public responses for valid addresses, persistent rate limits, an atomic claim and server-side JWT version checks. Existing sessions with no version map to version zero. Reserved .test addresses never receive mail. Challenge values are derived from high-entropy random nonces and a separate keyed context using the server secret, so the worker can reconstruct them for retries without storing plaintext. Password hashes, codes and tokens are excluded from mail logs. Keep the application secret separate from database backups. Provider-side tracking and retention require a separate review before real mail.

Authorization uses the existing complaint scope. Citizen access is owner-only, officers have departmental read scope, and only the assigned active officer can publish progress. Supervisors and administrators use the existing platform-wide visibility. Staff do not receive private review text or photographs in email. SQL parameters are hidden. No email delivery is attempted during normal disabled operation. Failed optional mail queue writes are isolated with a savepoint. Database-wide outages can still prevent writes. The outbox is durable but cannot guarantee delivery, provider timing or exactly-once semantics. Sleeping instances delay reminders and retries. No automatic historical mailing is performed.

Before any public release, approve an isolated inbox test, check sender eligibility and privacy, inspect a real Docker build and verify a private database restore. Separately authorize GitHub publishing, Render release and any hosted migration. No live change is included in this local handoff.

## Files created

- ENGAGEMENT_REPORT.md, docs/engagement.md
- backend/alembic/versions/0003_engagement.py
- backend/app/accounts.py, backend/app/letters.py, backend/app/mail.py, backend/app/reports.py
- backend/fonts/Devanagari.ttf, backend/fonts/Noto.ttf, backend/fonts/LICENSE
- backend/tests/test_engagement.py
- frontend/e2e/engagement.spec.ts
- frontend/src/CaseTools.tsx, frontend/src/Inbox.tsx, frontend/src/Recovery.tsx, frontend/src/engagement.css

## Files modified

- .env.example, Dockerfile, PROGRESS.md, README.md, docs/api.md, docs/operations.md
- backend/app/auth.py, backend/app/bootstrap.py, backend/app/db.py, backend/app/demo_data.py, backend/app/main.py, backend/app/models.py, backend/app/reviews.py, backend/app/schemas.py, backend/app/workflow.py
- backend/requirements-runtime.txt, backend/tests/conftest.py
- frontend/e2e/demo.spec.ts, frontend/index.html
- frontend/src/Detail.tsx, frontend/src/Workspace.tsx, frontend/src/api.ts, frontend/src/main.tsx, frontend/src/messages.ts, frontend/src/ui.tsx

The inventory covers project source, documentation and bundled assets. Local test clusters, temporary scripts, logs, build output, example reports and the preview database are ignored. The existing ignore rules already exclude .env, local data, dependencies, private keys and test artifacts.
