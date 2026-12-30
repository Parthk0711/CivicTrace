# CivicTrace

**Track Every Action. Trust Every Resolution.**

CivicTrace is an independent grievance accountability prototype from **Team TechForge** for **INCURSION 2027**, Glass Wall. Citizens file grievances and verify proposed resolutions. Department officers record ownership and attach evidence. Supervisors review disputes and escalations. Administrators configure the service.

- **TraceClock** computes SLA deadlines on the server, preserves the original deadline and logs ownership transfers and breaches.
- **ProofGate** validates uploads, checks exact and perceptual similarity and records the citizen's verdict separately from supervisory closure.
- **CivicLens** applies explainable minimum-sample rules to department breaches, dispute rates, evidence reuse, hotspots and repeated handoffs.
- **Complaint routing** uses a reproducibly trained TF-IDF logistic regression model. Citizens can override the suggested category. Similar reports remain eligible for separate submission.

## Round 2 · Glass Wall GW-3

[Upgrade report and screenshots](UPGRADE_REPORT.md) · [Private deployment, Turnstile and recovery guide](docs/operations.md) · [Read-only inventory](docs/inventory.sql)

Start the [isolated preview](docs/operations.md#local-rehearsal-without-touching-the-original-data) to see 108 Pune-inspired scenarios without changing the existing SQLite database. The ordinary setup below migrates the database selected by the environment. Back it up before an upgrade.

- Photo evidence remains optional. ProofGate blocks unsuitable citizen photos at upload and checks every submitted image again on the server. Use JPEG, PNG or WebP up to 4 MiB, 16 megapixels and 10,000 pixels per side. Choose an image at least 180 pixels on its shorter side and 75,000 pixels in total. Up to four photos are allowed. A failed check requires replacement, removal or a successful retry.
- The [bundled TinyCLIP model](backend/vision/README.md) compares visual content with civic and unrelated subjects. It cannot certify truth, detect all edits or prove physical work. Officer proposals still allow reuse with visible warnings.
- Accepting a repair records citizen verification. Optional 1–5 star feedback measures service quality separately. The owner may submit later or edit with a timeline entry. Four- and five-star reviews divided by all reviews give the satisfaction rate. Unrated cases affect response rate only.
- Human verification defaults to disabled. After Cloudflare setup, enable it with the [managed widget instructions](docs/operations.md#configure-cloudflare-turnstile-after-approval). No frontend rebuild or client secret is required.
- Existing installations keep their records. To replace older scenarios, review individual complaint IDs and use the [one-time operator procedure](docs/operations.md#one-time-data-replacement). A hosted demo flag alone cannot identify a test submission.

## Run locally

Install Python 3.12 and Node.js 22. Run commands from the repository root. The default local database is SQLite.

### Windows PowerShell

```powershell
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
$env:PYTHONPATH = "backend"
& $python -m alembic -c backend/alembic.ini upgrade head
& $python -m app.seed
& $python -m app.evaluate
npm.cmd --prefix frontend run build
& $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

### macOS and Linux

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
test -f .env || cp .env.example .env
export PYTHONPATH=backend
python -m alembic -c backend/alembic.ini upgrade head
python -m app.seed
python -m app.evaluate
npm --prefix frontend run build
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

The production bundle is served at [http://127.0.0.1:8000](http://127.0.0.1:8000). API documentation is at [http://127.0.0.1:8000/api/docs](http://127.0.0.1:8000/api/docs). For frontend development, start `npm --prefix frontend run dev` in a second terminal and open [http://127.0.0.1:5173](http://127.0.0.1:5173). Vite proxies API traffic to port 8000.

The backend trains the model once per process on its first request for a classification. `python -m app.evaluate` trains the same model on a fixed 75/25 split and writes the measured results to `datasets/evaluation-results.json`. Configure `ROUTING_CONFIDENCE` to tune the manual-review threshold.

### Local demo

The local demo password is `CivicTrace2027!`.

| Role | Login |
| --- | --- |
| Citizen | `citizen@civictrace.test` |
| Road Maintenance officer | `officer@civictrace.test` |
| Sanitation officer | `sanitation@civictrace.test` |
| Supervisor | `supervisor@civictrace.test` |
| Administrator | `admin@civictrace.test` |

Open [/demo](http://127.0.0.1:8000/demo) for the walkthrough. Use synthetic text and pictures. Submit a pothole, transfer it to Sanitation and back, simulate a breach from the admin account, and reuse the original image in an officer resolution. Reject it as the citizen, reopen it as the supervisor, then propose a second attempt and accept it. Public verification totals and CivicLens alerts reflect the recorded events. Admins can simulate a deadline breach on an open demo case. Bulk removal is restricted to the offline operator procedure.

The demo page includes downloadable, labelled synthetic before and after illustrations. For the citizen upload, use the exact original illustration, the reserved demo citizen and the roads category. The officer can then reuse the original and submit the repair image on the second attempt.

## Architecture

```mermaid
flowchart LR
  Browser[React and Vite] --> API[FastAPI]
  API --> Rules[State machine and TraceClock]
  API --> Model[TF-IDF classifier and duplicate matching]
  API --> Images[ProofGate and image storage]
  Rules --> DB[(PostgreSQL or local SQLite)]
  Images --> DB
  API --> DB
```

```mermaid
erDiagram
  DEPARTMENT ||--o{ CATEGORY : routes
  DEPARTMENT ||--o{ USER : staffs
  DEPARTMENT ||--o{ COMPLAINT : owns
  CATEGORY ||--o{ COMPLAINT : classifies
  USER ||--o{ COMPLAINT : files
  COMPLAINT ||--o{ AUDIT_EVENT : records
  COMPLAINT ||--o{ NOTIFICATION : triggers
  COMPLAINT ||--o{ EVIDENCE_RECORD : contains
  COMPLAINT ||--o{ RESOLUTION : attempts
  RESOLUTION ||--o{ EVIDENCE_RECORD : supports
  RESOLUTION ||--o| FEEDBACK : receives
  USER ||--o{ FEEDBACK : writes
  COMPLAINT ||--o{ COMPLAINT_SUPPORT : attracts
  USER ||--o{ COMPLAINT_SUPPORT : records
```

```mermaid
stateDiagram-v2
  [*] --> Submitted
  Submitted --> Assigned
  Assigned --> InProgress: Officer accepts
  InProgress --> Assigned: Department transfer
  Assigned --> AwaitingVerification: Officer proposes
  InProgress --> AwaitingVerification: Officer proposes
  Reopened --> AwaitingVerification: Officer proposes again
  AwaitingVerification --> CitizenVerified: Citizen accepts
  AwaitingVerification --> Disputed: Citizen rejects
  Disputed --> Reopened: Supervisor reopens
  AwaitingVerification --> Reopened: Supervisor reopens
  Disputed --> SupervisorClosed: Supervisor records decision
  AwaitingVerification --> SupervisorClosed: Verification window expires
```

Escalation is recorded separately from workflow state. Audit records preserve prior and next states, actor role, timestamp, reasons and ownership changes. Application routes only append complaint audit events. Only an approved offline maintenance plan can replace selected demonstration records. The audit log has no cryptographic immutability guarantee.

## Tests and evaluation

```sh
python -m pytest backend/tests -q
npm --prefix frontend test
npm --prefix frontend run build
```

For Playwright, seed an isolated demonstration database and start the built app as above. The browser test files add a synthetic complaint, so use a disposable database. From `frontend`, run `npx playwright install chromium` followed by `npm run test:e2e`. Set `CIVICTRACE_URL` for a different local URL and `CIVICTRACE_DEMO_PASSWORD` for a non-default local demo password. Hosted-mode tests use the four separate `DEMO_*_PASSWORD` values. GitHub Actions is configured for SQLite API tests, frontend unit tests and Chromium tests against an isolated PostgreSQL service.

- [API guide](docs/api.md)
- [Evaluation method and results](EVALUATION.md)
- [Implementation plan](PLAN.md) and [progress checklist](PROGRESS.md)

## Free cloud deployment for INCURSION 2027

The hosted hackathon demo uses one Render Free Docker web service and one external Neon Free PostgreSQL project. React and FastAPI share the same HTTPS origin under Render's free `onrender.com` domain. Credentials, complaints, audit history, notifications and image bytes are persisted in Neon; the container's filesystem is disposable. Keep both accounts on their free plans and within their usage limits to target ₹0.

For the existing installation, keep the current service, Neon project and four generated role passwords. Follow the [release checklist](docs/operations.md#release-and-rollback) after approval. Sections 1–3 below describe a new installation only.

### 1. Prepare GitHub

Install [Git for Windows](https://git-scm.com/download/win) if needed and sign in to [GitHub](https://github.com/). Create an empty repository called `CivicTrace` (private is suitable). Leave initialization options such as a README unchecked if uploading this existing project.

Open PowerShell in the CivicTrace folder. If this folder already has a Git repository, skip `git init` and review its existing remote with `git remote -v`.

```powershell
git init -b main
git add .
git status --short
git diff --cached --name-only
git check-ignore .env civictrace.db
git commit -m "Prepare CivicTrace for free cloud hosting"
git remote add origin https://github.com/YOUR_USERNAME/CivicTrace.git
git push -u origin main
```

Before committing, inspect the staged names. The real `.env`, local database and SQLite sidecar files, downloaded tools, private keys, evidence files and generated frontend assets must be absent. Git ignore rules do not remove files already tracked. If a real secret has ever been committed, rotate it before publishing and remove it from Git history. The example environment file contains placeholders, and the documented local demo password is for local synthetic fixtures only.

### 2. Create the Neon Free database

1. Open [Neon](https://console.neon.tech/) and sign up using the Free plan.
2. Create one new project named `civictrace-demo`. Choose a region near the Render service and your audience.
3. In the project dashboard, select **Connect**, choose the default database and role, and turn off connection pooling to obtain the direct PostgreSQL connection string. A direct connection is suitable for this single small service and its Alembic migrations.
4. Copy the connection string privately. Keep its SSL settings, including `sslmode=require` and `channel_binding=require` if provided. The application understands PostgreSQL URLs from Neon and uses psycopg.

Example with placeholders only.

```text
postgresql://ROLE:PASSWORD@HOST.neon.tech/neondb?sslmode=require&channel_binding=require
```

Do not put this string in GitHub, commit messages, source files or screenshots. The fresh Neon database will be initialized with synthetic data. Your existing local SQLite records stay in your workspace.

### 3. Create the Render Free web service

1. Open [Render](https://dashboard.render.com/) and sign in. Use a free workspace without adding a payment method.
2. Choose **New → Blueprint**, authorize access to the CivicTrace GitHub repository, and select its main branch. Render reads the included `render.yaml`.
3. Inspect the resources before applying. The Blueprint specifies exactly one Docker web service on the **Free** compute plan, with no Render database, disk, background worker or other paid resource.
4. Set `DATABASE_URL` to the full Neon connection string. Keep the generated `SECRET_KEY` and four generated demo passwords. Render stores these as service environment variables.
5. Apply the Blueprint. Wait until the Docker build and deployment finish, and open the resulting free `onrender.com` URL.

If the Blueprint screen does not permit this combination, create **New → Web Service** manually instead. Choose the same repository and branch, Docker runtime, root directory (leave blank), Dockerfile path `./Dockerfile`, and Free plan. Set the health check path to `/api/ready` under Advanced. Enter all variables below in **Environment**. Use Render's Generate button or a private password manager for secrets.

| Environment variable | Value |
| --- | --- |
| `APP_ENV` | `production` |
| `DEMO_MODE` | `1` |
| `ISOLATED_DEMO` | `1` |
| `DISABLE_CLOCK` | `1` |
| `EVIDENCE_STORAGE` | `database` |
| `DATABASE_URL` | The private Neon connection string |
| `SECRET_KEY` | Generated random secret, at least 32 characters |
| `DEMO_CITIZEN_PASSWORD` | Generated distinct password, 16–128 characters |
| `DEMO_OFFICER_PASSWORD` | Generated distinct password, 16–128 characters |
| `DEMO_SUPERVISOR_PASSWORD` | Generated distinct password, 16–128 characters |
| `DEMO_ADMIN_PASSWORD` | Generated distinct password, 16–128 characters |

Render sets `PORT` itself. The Docker start script applies Alembic migrations and initializes the demo before launching one Uvicorn worker. The startup operation is repeatable and preserves existing records. It retries transient PostgreSQL connection failures, and the server evaluates outstanding deadlines before accepting traffic after each wake. While hosted, workflow reads and actions evaluate deadlines without a continuous database polling loop. The atomic escalation update prevents repeated escalation audits.

### 4. Verify the public URL and demo roles

- Open the homepage and `/api/health`. The health endpoint checks actual database connectivity. Render itself checks `/api/ready` to avoid keeping Neon awake with repeated SQL queries.
- Use the same demo email addresses from the Local demo table, with the corresponding private Render role password. Both officer accounts use the officer password. Keep supervisor and administrator passwords private and give them only to authorized demonstrators. The public login page cannot create reserved demo accounts.
- Follow `/demo` and verify submission, category recommendation, breach simulation, evidence reuse screening, citizen rejection and later verification. Admin-only demo commands require a valid administrator session. Use fictional data.
- Restart or redeploy the service and confirm the same complaint reference, audit events and downloadable evidence still exist. The same Neon database URL and JWT secret preserve data and active sessions across restarts.

To rotate a hosted demo password, change its environment value and redeploy. The account's hash is updated upon the next valid sign-in with the new secret. Existing access tokens expire after two hours; rotate the JWT secret to revoke them immediately.

### 5. Keep hosting at ₹0

Review the live plan and usage pages before the event, since provider allowances may change.

| Free service | Current limitation |
| --- | --- |
| Render | 512 MB memory, one instance, 750 shared instance hours per workspace each month. Sleeps after 15 minutes without inbound traffic, with an approximately one-minute wake-up. |
| Render bandwidth/builds | Included monthly allowances apply. With no payment method, excess outbound bandwidth can suspend services and exhausted build minutes pause new builds. Render can also suspend free services for unusually high outbound traffic, including external database use. |
| Neon Free | 100 CU-hours per project per month, 1 GB PostgreSQL storage per project, 5 GB monthly public network transfer per project, automatic compute suspension after five idle minutes. |
| Availability | Free services may restart and lack a production uptime guarantee. Deadline work catches up when CivicTrace starts or a relevant request arrives. A deadline during sleep is recorded when processing resumes. |

At the minimum Neon compute size (0.25 CU), 100 CU-hours corresponds to about 400 active hours, including inactivity time before suspension. Keep image uploads small, keep one service and one project, avoid uptime pingers, and monitor both billing dashboards. The application retains the existing 4 MiB image and 17 MiB request limits. Storage and transfer consumed by image evidence count toward Neon limits. Leave Render's payment method unset and avoid paid upgrades or add-ons.

Official references are [Render Free](https://render.com/docs/free), [Render pricing](https://render.com/pricing), [Render Blueprints](https://render.com/docs/blueprint-spec), and [Neon Free plan limits](https://neon.com/docs/introduction/plans).

### Local deployment verification

Round 2 verification used disposable SQLite and TLS PostgreSQL 17 databases. See the [test results, memory measurements and limits](UPGRADE_REPORT.md). Actual Render container memory and live Neon behavior require a separately approved release.

## Prototype limits and roadmap

- Public aggregates use a minimum group of three. Published localities come from a bounded list. The Pune examples are neighbourhood labels with no official ward designation. A production rollout needs a jurisdiction-maintained ward catalog and stronger disclosure controls for overlapping time and category filters.
- Evidence checks can surface reuse and inconsistent timestamps. They cannot establish whether a repair occurred. Image similarity and text matching use bounded prototype heuristics.
- Duplicate matching uses text, category, recency and optional coordinates or matching ward. Citizens can support a related complaint, but support does not grant access to private details or provide a subscription feed.
- Some workflow records are represented as structured audit events or related resolution fields. CivicLens alerts are recalculated from current records. A larger deployment would benefit from stored review dispositions, indexed similarity search and a retention policy.
- Evidence processing uses Pillow, ImageHash and CPU ONNX Runtime. Routing and the evaluation use scikit-learn and NumPy-backed operations. OpenCV and Pandas are not dependencies.
- The escalation policy routes to supervisors or admins. Multi-tier chains, per-category SLA exceptions, email, SMS and voice input are outside this build.
- Hindi and Marathi cover key citizen labels, status and verification actions, authentication, new photo validation messages and feedback. Some older workspace and staff copy remains English. User-submitted descriptions are shown as written. Automated accessibility checks cover selected mobile navigation paths.
- Complaint scenarios and routing training data are synthetic. Image validation also uses credited public-domain test photos and a pretrained visual model. Evaluation figures describe this corpus only. Deployments handling real complaints require operational privacy controls, audit retention and independently labelled evaluation data.

## Local engagement upgrade (schema 0003)

[Setup and release guide](docs/engagement.md) · [API](docs/api.md) · [QA and limitations](ENGAGEMENT_REPORT.md)

Use a separate local database. Install the updated Python requirements and rebuild the frontend before running bootstrap. No hosted credentials are needed for local use. The normal default keeps outbound mail and mandatory registration verification off. To test the full email path without network delivery run the backend tests. Recovery explicitly reports disabled transport. Open a complaint for the workflow stages, image comparison and reports. The bell opens a preview and Settings controls optional mail. The original demo walkthrough remains available at /demo.
