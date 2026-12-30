# CivicTrace engagement and release guide

This is a local development revision. Publishing, using an external inbox and touching hosted data are separate approval steps. No account or payment is needed for local previews or automated tests.

## Local inspection

Use [the local preview](http://127.0.0.1:8031/login). The synthetic citizen is citizen@civictrace.test and the road officer is officer@civictrace.test. These local accounts use the existing public rehearsal password in [operations](operations.md). Open separate tabs for each role.

1. In the citizen tab open [case 100](http://127.0.0.1:8031/workspace/complaints/100). Compare the two attempts. Move the slider with arrow keys, switch views, enlarge it and download the two PDFs. An older upload with no time on record is labelled as such.
2. As the road officer open [case 1](http://127.0.0.1:8031/workspace/complaints/1), select Add Progress Update, write a public remark and save. Refresh case 1 as the citizen. Check the timeline and bell. An Internal note is staff-only.
3. In Settings save email preferences, reload and check the values. In the bell open View all notifications and filter by unread. The centre refreshes once a minute in a visible tab. Automatic refresh pauses in a hidden tab.
4. Try Forgot password. This preview discloses disabled delivery. It never displays a token or a successful send. The OTP screen is only entered during a registration with verification enabled. Self-registration with mandatory verification off keeps the old behaviour. No reserved demo mailbox is eligible for recovery or delivery.

To restart on this Windows checkout, run from the root after ensuring port 8031 is free. The following uses the separate preview file. It does not read a hosted database URL.

~~~powershell
$env:Path = "$PWD\.tools\node-v22.16.0-win-x64;$env:Path"
$python = ".\.tools\python\python.exe"
$env:PYTHONPATH = "backend"
$env:DATABASE_URL = "sqlite:///.tools/engagement-preview.db"
$env:APP_ENV = "development"
$env:DEMO_MODE = "1"
$env:EVIDENCE_STORAGE = "database"
$env:EMAIL_ENABLED = "0"
$env:EMAIL_VERIFICATION_ENABLED = "0"
$env:TURNSTILE_ENABLED = "0"
$env:APP_BASE_URL = "http://127.0.0.1:8031"
& $python -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
& $python -m app.bootstrap
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8031
~~~

Keep the previous local preview stopped when switching releases. This repository serves one shared frontend/dist folder. A backend left running on an older revision cannot serve the new API endpoints.

## Optional Brevo setup after inbox authorization

1. Create a free account at [Brevo](https://www.brevo.com/). Verify your email and complete any requested business, phone or transactional sending review. Check [free limits](https://help.brevo.com/hc/en-us/articles/208580669-FAQs-What-are-the-limits-of-the-Free-plan). Stay on Free. No new domain is needed by the code.
2. In Settings, open Senders, Domains & Dedicated IPs and select Senders. Choose Add a sender. Enter CivicTrace | Team TechForge and an address you control. Follow [Brevo's sender verification process](https://help.brevo.com/hc/en-us/articles/208836149-Create-a-new-sender-From-name-and-From-email). Free mailbox providers can have identity, rewriting or deliverability restrictions. If the provider refuses the sender or requires domain authentication, leave sending and verification off and ask Brevo about permitted free options. Never impersonate PMC.
3. Open Settings → SMTP & API → API Keys & MCP. Follow [Create and manage API keys](https://help.brevo.com/hc/en-us/articles/40159485019794-Create-and-manage-your-API-keys). Generate an API key for this integration. Keep it in a private password manager. Do not use an SMTP credential, a VITE variable, a screenshot, Git or a chat.
4. For the first authorized inbox test use a separate empty SQLite demo, local-only origin and a private .env at project root. Keep existing keys and edit only relevant lines. Shell variables override .env, so start a fresh terminal. Set these values privately. Choose a unique random SECRET_KEY of at least 32 characters for local mail testing. Keep the existing production SECRET_KEY unchanged.

| Variable | Value or default |
|---|---|
| EMAIL_ENABLED | 0 until an authorized delivery test, then 1 |
| EMAIL_VERIFICATION_ENABLED | 0 until real verification delivery works and enabling it is explicitly approved |
| BREVO_API_KEY | Private API key |
| BREVO_SENDER_EMAIL | Verified sender |
| BREVO_SENDER_NAME | CivicTrace &#124; Team TechForge |
| EMAIL_REPLY_TO | Optional monitored address |
| APP_BASE_URL | http://127.0.0.1:8031 locally or https://civictrace-ub1b.onrender.com in production. No path or trailing query |
| EMAIL_DAILY_LIMIT | 300 maximum. Use a lower number to share an account with other systems |
| ADMIN_EMAIL_MODE | summary by default or individual for each registration |

5. Set EMAIL_ENABLED to 1 only in the isolated test and restart. Keep verification off. Register only your authorized inbox. Verify the actual welcome message, text alternative, links, sender identity and spam placement. Request recovery, check the link host and expiry, change the password, check the old session fails and confirm the security email. Do not save the recovery link. Check the provider's [tracking and privacy settings](https://help.brevo.com/hc/en-us/articles/11643306229906-Can-I-anonymize-the-tracking-of-opens-and-clicks-for-my-emails). Confirm with Brevo how to suppress link rewriting, click logging and message retention for sensitive mail before enabling it on shared accounts. Brevo processes message contents. The app has no tracking pixels, and the reset secret travels in a URL fragment removed by the landing screen.
6. Only after delivery testing and approval, set EMAIL_VERIFICATION_ENABLED to 1 in the isolated environment and restart. Use a second authorized mailbox or approved alias. Check the six-digit code, wrong-code handling, resend after a minute, welcome message and redirect. Never paste real codes into diagnostics. If interrupted, return to /verify-email in the same tab or restart registration after the cooldown. If verification is enabled without a working provider, registration fails closed. Existing sign-in remains available.

## Queue behaviour

The [Brevo HTTPS API](https://developers.brevo.com/reference/send-transac-email) receives one recipient per request. The [batch idempotency header](https://developers.brevo.com/docs/heterogenous-versions-batch-emails) has a limited lifetime. Database event keys, a claim lease and the same UUID on retries reduce duplication. Exactly-once delivery across crashes and long outages is not guaranteed. An accepted response means provider acceptance only. There is no delivery webhook. A template uses a complaint reference and short public details, never private image attachments or internal notes.

One application worker wakes after commit, startup or the next due time. Restart recovers queued and retrying jobs and abandoned leases. Up to six attempts use exponential delays. Permanent errors stop. A daily UTC counter conservatively counts attempts including timeouts. Up to 20 slots are held back for security mail. An exhausted local allowance defers queued work until the next UTC day. A delayed link or OTP may expire and be cancelled. Request a new one after the provider recovers. A missing key, disabled delivery, the public development secret or an ineligible address prevents outbound delivery. Optional events during disabled delivery are not backfilled.

Routine administrator summaries are grouped by UTC day, for the next wake after midnight. Unassigned complaints and urgent escalations are handled separately. Turn off routine messages per account in Settings. Staff responsibility is checked again before dispatch. A supervisor or administrator has platform-wide visibility under the existing role model. Officers receive email only for cases currently assigned to them. Reminder generation depends on TraceClock. Production runs deadline checks on workflow traffic and cold start. Service sleep delays processing, and a startup sweep records in-app events without mailing a historical backlog. The worker uses no external scheduler and should run in one process.

For private troubleshooting use aggregate counts only, for example SELECT state, count(*) FROM email_outbox GROUP BY state. Never dump account challenges, email payloads, JWTs, addresses, .env or provider responses into shared logs.

## Deployment only after approval

1. Review the diff and tests. Rehearse bootstrap on a separate copy of the old schema. Obtain and verify the restore of a private backup per [operations](operations.md). No fixture replacement, reset or destructive downgrade is required.
2. Use Python 3.12 with the updated runtime requirements. In a Docker-enabled environment run the following from the repository root.

~~~sh
docker build -t civictrace-engagement .
~~~

   Build checks exercise the existing offline model and bundled fonts. Start one container against a disposable PostgreSQL database using private environment configuration. Verify startup, /api/ready, /api/health and both downloads. Measure memory under simultaneous image and report activity before a public rollout.
3. In the existing Render service open Environment. Set APP_BASE_URL to the HTTPS origin above. Keep both email flags at 0 initially. Retain all current Neon, Turnstile, service secret, environment, demo and role password settings. Use Save only while preparing. Never create a second hosted database. Check auto-deploy settings before publishing any GitHub changes.
4. Once publication and deployment are approved, commit only reviewed source and documentation, push the feature branch to the existing GitHub origin, review CI and merge into main. Deploy the approved commit through the existing Render integration. The existing start script invokes app.bootstrap, which applies Alembic 0003 and preserves populated complaints. For a manually controlled database use python -m alembic -c backend/alembic.ini upgrade head with PYTHONPATH set to backend and the intended private DATABASE_URL. Run this once in the release window. Do not point a rehearsal at Neon.
5. Confirm the Render commit, health, ready, /api/config, public totals and existing role logins. Check complaint history, old evidence, feedback, language, PDF downloads and authenticated navigation. Avoid test writes to shared data without permission.
6. After an authorized isolated inbox test, set the private Brevo variables in Render. Obtain separate approval before turning on live email, since real role mail can begin immediately. Test an authorized mailbox again. Enable verification only after a confirmed working inbox and explicit approval. If delivery fails, disable mandatory verification first, then mail. Roll back the application if necessary and retain the additive schema. Old builds do not implement session version checks. Invalidate outstanding sessions before a security rollback.
