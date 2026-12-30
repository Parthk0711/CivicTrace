# API overview

Open `/api/docs` for the generated OpenAPI interface. Sign in with JSON at `POST /api/login` and send the returned access token as an Authorization bearer token. The browser holds this token in session storage and removes it on sign-out. Complaint actions read the current role from the database.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/config` | Turnstile status and public key only |
| `POST /api/validate-photo` | Authenticated advisory preflight. Multipart photo, JSON payload containing text and category_id, optional previous parts and dispute flag |
| `POST /api/complaints/{id}/feedback` | Owner-only feedback on an accepted attempt, unique per complaint |
| `PATCH /api/complaints/{id}/feedback` | Edit the same review and append an audit record |
| `GET /api/health` | Check database access and demo mode |
| `GET /api/catalog`, `GET /api/public` | Category routing configuration and public aggregate statistics |
| `POST /api/register`, `POST /api/login`, `GET /api/me` | Citizen registration and sign-in |
| `POST /api/suggest` | Citizen routing suggestions, estimate and potential duplicates |
| `GET /api/complaints`, `GET /api/dashboard` | Role-scoped complaint search and workspace data |
| `POST /api/complaints` | Submit a citizen complaint |
| `GET /api/complaints/{id}` | Authorized complaint details, attempts and timeline |
| `POST /api/complaints/{id}/actions` | Perform a role- and state-checked workflow action |
| `POST /api/complaints/{id}/support` | Persist support for a matching duplicate |
| `GET /api/evidence/{id}` | Read a private, validated image |
| `GET /api/notifications`, `PATCH /api/notifications` | List and acknowledge in-app notifications |
| `GET /api/supervisor/review` | Review flagged evidence, workload, reopened cases and decisions |
| `GET /api/admin` and `/api/admin/*` | Manage policy, roles, categories and inspect complaint audit events |
| `POST /api/demo/breach/{id}`, `POST /api/demo/reset` | Admin breach simulation and a retired reset route that refuses deletion |
| `GET /api/demo/illustrations/{variant}` | Download the labelled synthetic before or after illustration |

Submission and action endpoints use multipart form data with a JSON text field named `payload` and up to four repeated `photos` parts. Image requests are capped at 4 MiB each and the entire request at 17 MiB. API dates use UTC Unix seconds. Public date filters accept inclusive `after` and exclusive `before` timestamps.

When enabled, send a fresh turnstile_token in the login or registration JSON or inside the complaint payload. Action names are login, register and complaint. Photo checks return ACCEPTED, or an HTTP 422 decision code, or HTTP 503 for an unavailable dependency. A successful preview grants no authorization. Submission rechecks the actual bytes and final complaint context.

Feedback JSON accepts a required integer rating in 1–5, an optional dimensions map (quality, timeliness, communication, experience) with integer ratings in 1–5, an optional list of distinct supported tags and an optional comment up to 500 characters. PATCH sends the replacement review. The server selects the owner, department and accepted attempt. Other roles never receive the comment. Public satisfaction and subgroup results require samples of at least three. Rates are fractions in the API and percentages in the UI.

## Engagement endpoints (0003)

All paths below use /api. Protected operations require the existing bearer token. POST and PUT use JSON except the existing multipart actions endpoint. Times are Unix seconds.

- POST /register retains the previous result in optional mode. Mandatory mode returns verification_required, an opaque registration ticket and retry_after. No user session exists yet. The Turnstile action remains register.
- POST /verify-email accepts ticket and a six-digit code string. Success issues access_token and user. POST /resend-code accepts ticket and returns a replacement ticket. Five verification attempts, ten minutes validity, sixty seconds between codes. A registration can be resumed from its original tab for up to a day.
- POST /forgot-password accepts email. For valid addresses it returns a generic message, or a common 503 if recovery is unavailable. POST /reset-password accepts token, password and confirmation. A single use increments the account session version. Never put credentials in query strings.
- GET /email-preferences returns enabled and preferences. PUT accepts a partial mapping of supported keys to booleans. Security messages cannot be disabled.
- GET /notifications accepts page (1-based), size (1–50) and category (all, unread, updates, assignments, alerts, resolutions, account). Returns unread, items and more. Account notices have null complaint_id. PATCH /notifications?notification_id=N marks one owned row, omitting the ID marks all owned rows.
- POST /complaints/{id}/actions accepts action progress and a nonblank reason from the active assigned officer. The existing note action is internal. GET /complaints/{id} includes verification_end and evidence uploaded_at, nullable for old evidence.
- GET /complaints/{id}/reports/acknowledgement and /reports/resolution return private no-store A4 PDFs under the complaint access policy. Resolution returns 409 before closure. A missing or inaccessible case returns 404. Citizen comments stay private to the author.
