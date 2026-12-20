# API overview

Open `/api/docs` for the generated OpenAPI interface. Sign in with JSON at `POST /api/login` and send the returned access token as an Authorization bearer token. The browser holds this token in session storage and removes it on sign-out. Complaint actions read the current role from the database.

| Endpoint | Purpose |
| --- | --- |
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
| `POST /api/demo/breach/{id}`, `POST /api/demo/reset` | Admin controls for an isolated synthetic instance |
| `GET /api/demo/illustrations/{variant}` | Download the labelled synthetic before or after illustration |

Submission and action endpoints use multipart form data with a JSON text field named `payload` and up to four repeated `photos` parts. Image requests are capped at 4 MiB each and the entire request at 17 MiB. API dates use UTC Unix seconds. Public date filters accept inclusive `after` and exclusive `before` timestamps.
