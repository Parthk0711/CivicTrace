# CivicTrace · Round 2 upgrade report

**Team TechForge · INCURSION 2027 · Glass Wall GW-3**

[Local preview](http://127.0.0.1:8027/) · [Guided demo](http://127.0.0.1:8027/demo) · [Run and restore instructions](docs/operations.md)

The starting tree was clean. Local branch `checkpoint/pre-round2` preserves `a3c5b6f`. Work is on `feature/incursion-round2`. The preview uses `.tools/round2-preview.db`. The original SQLite file was opened only for a read-only inventory. No hosted database connection, external deployment, purchase or Git push was made.

## What changed

1. Inspected all tracked project areas, including the original setup documents, code, routes, tests, CI, Docker, Blueprint, Alembic and storage. The Render definition still requests a single free service and an external database. No new required hosted setting was introduced.
2. Citizen uploads get preview checks, inline outcomes, retry, mobile capture, replacement and removal. FastAPI independently screens the submitted bytes and final text before creating the complaint. A changed context prompts another check. Canceled or obsolete requests cannot approve replacements. A complaint may be filed without photos. A rejected photo cannot go with it.
3. Added explicit Cloudflare Managed rendering and Siteverify for registration, sign-in and complaint creation. Preserved JWT, Argon2, rate limits and role checks. Added confirmation and independent keyboard-operated password visibility controls.
4. Added owner-only, optional ratings, four dimensions, eight tags, comments up to 500 characters, skip, return and edit. Audit events record editor, time, prior rating and new rating. Comments are excluded from staff views and public data. Verification remains a workflow decision separate from a review.
5. Added 108 versioned scenarios, an offline allowlist planner and supervised replacement. Retired the unsafe bulk web reset. Kept administrator breach simulation, role management, deadline policy, departmental scope and resolution evidence warnings. Configuration changes now leave an administrator activity record.
6. Added an original Pune streetscape, language, contrast theme and text-size tools, service shortcuts, live totals, privacy/help content and a redesigned public dashboard. The [PMC service navigation](https://www.pmc.gov.in/en) informed the organization. CivicTrace is independent. Role screens provide priority cases, assignments, deadlines, notices, recent activity, review queues and analytics. Details show ownership, timeline, transfer history, escalation, proposed repairs, side-by-side images and role-specific actions.
7. Extended Marathi and Hindi strings for authentication, evidence checks and feedback. Bundled a Devanagari font. Split chart loading from the entry bundle and batched dashboard name lookups.
8. Tested isolated SQLite and PostgreSQL upgrades, user preservation, cleanup and restart recovery. The Dockerfile loads the bundled visual model at build time to catch missing runtime dependencies.

## Screens

| Page | Before | After |
| --- | --- | --- |
| Home | [Original](docs/screens/before-home.png) | [Pune homepage](docs/screens/after-home.png) |
| Phone | [Original](docs/screens/before-mobile.png) | [English](docs/screens/after-mobile.png) and [Marathi dark mode](docs/screens/after-marathi.png) |
| Sign in | [Original](docs/screens/before-login.png) | [Updated](docs/screens/after-login.png) and [official test widget](docs/screens/after-turnstile-test.png) |
| Public reporting | [Original](docs/screens/before-public.png) | [Updated](docs/screens/after-public.png) |
| Citizen workspace | [Original](docs/screens/before-workspace.png) | [Updated](docs/screens/after-workspace.png) |
| Case detail | [Original](docs/screens/before-detail.png) | [Awaiting verification](docs/screens/after-detail.png) |

![Updated CivicTrace home](docs/screens/after-home.png)

![Two photo decisions and disabled Next button](docs/screens/after-evidence.png)

![Optional satisfaction dialog](docs/screens/after-review.png)

## Verification results

| Check | Observed outcome |
| --- | --- |
| Before changes | 8 backend tests, 2 frontend tests and 2 Chromium tests passed. Vite build passed. |
| Backend | 25 pytest cases passed. Two warnings remain from Starlette/AnyIO and scikit-learn/SciPy. |
| Frontend | 3 Vitest cases passed. TypeScript and production Vite build succeeded. Chart code loads separately. |
| Browser | 5 Playwright tests passed on isolated SQLite. The 5 also passed on PostgreSQL 17 over TLS before the final CSS/metric icon polish. |
| Responsive check | 19 page/role combinations × 360, 390, 768, 1024 and 1440 px. Chromium detected no document-level horizontal overflow. Light and dark modes sampled. Tables scroll within their containers. |
| Workflow | Login, service preselection, invalid photo replacement, stale response, routing, department transfers, breach, reused officer image, rejection, reopening, second resolution, acceptance, rating, notifications and CivicLens passed. API tests also cover citizen registration, role promotion, reassignment and wrong-owner restrictions. |
| Challenge | A 390 px Chromium test displayed the real Cloudflare widget with official dummy keys on loopback and completed a Siteverify-backed login with HTTP 200. Simulated server responses covered missing, invalid, wrong action, wrong host, expired, duplicate, network error and hosted test-key rejection. |
| Persistence | 0001 → 0002 preserved a sentinel user on both dialects. Two bootstraps kept 108 fixtures. Alembic check found no pending model differences on the preview. A disposable SQLite allowlist test preserved a second unrelated complaint, its user and password field and passed foreign-key checks. |
| Cold restart | A terminated pooled PostgreSQL connection recovered. A deliberately overdue case escalated exactly once across restart and repeat requests. Image bytes remained available. |
| Routing | 27 held-out synthetic cases returned 77.78% accuracy and 75.95% macro F1. The evaluation matched 46 accepted attempts to 46 citizen-verified closures. See [evaluation](EVALUATION.md). |

Use the [README test commands](README.md#tests-and-evaluation) against disposable data only. The browser suite creates and modifies cases. The two PostgreSQL stress runs used a local Windows test harness, a dedicated TLS cluster, one worker and the Render-style production flags with temporary role passwords.

## ProofGate and visual matching

The original implementation decoded pixels for perceptual hashing. It had no category-aware visual classifier. This revision uses the [quantized TinyCLIP image graph](backend/vision/README.md), offline text embeddings and a bounded prompt vocabulary. Description hints include English and selected Marathi and Hindi terms. They influence category matching. This is not unrestricted natural-language reasoning.

- File validation checks actual format, decoding, signature, frame count, 4 MiB, 16 megapixels and 10,000 pixels per side. Orientation is applied, transparency flattened and metadata removed. New uploads are stored as JPEG with a maximum side of 1,600 pixels. Old evidence bytes are retained.
- Citizen quality checks require a 180-pixel short side and 75,000 pixels. At a maximum 512-pixel analysis size, extreme exposure uses the 2nd and 98th brightness percentiles. Luminance range, standard deviation, entropy and Laplacian variance guard against blank, obstructed or blurry images. Thresholds live in [vision.py](backend/app/vision.py).
- File and quality failures receive specific rejection codes. Strong visual mismatches return REJECTED_IRRELEVANT or REJECTED_UNSUPPORTED_EVIDENCE. Exact reuse is blocked. Perceptual proximity within six bits, ambiguous relevance, recognized generator metadata and implausible time evidence can require replacement. REQUIRES_REVIEW blocks the current photo and asks for another. There is no separate citizen appeal queue. Missing timestamp metadata alone is neutral. No AI-origin score is assigned.
- The serialized worker uses CPU inference only. A missing model or inference error returns HTTP 503, with retry or removal available. No image is sent to an AI service. Model files are bundled. A fixed, byte-identical synthetic road illustration is accepted only for the reserved demo citizen in demo mode for the roads category. Internal scenario generation uses labelled schematics. Officer evidence follows its separate warning-based policy.
- Seven relevant example photos passed under their intended categories. The [pothole](backend/tests/samples/README.md), [overflowing waste](https://commons.wikimedia.org/wiki/File:Overflowing_garbage.jpg), [leaking pipe](https://commons.wikimedia.org/wiki/File:Leak_in_rusted_pipe_side_view.jpg), [street lamp](https://commons.wikimedia.org/wiki/File:Street_lamp_post.jpg), [drain grate](https://commons.wikimedia.org/wiki/File:Storm_drain_grate_in_Seminole,_Florida.jpg), [park bench](https://commons.wikimedia.org/wiki/File:ParkBench.jpg) and [transformer](https://commons.wikimedia.org/wiki/File:Transformer_on_Pole.JPG) were checked locally. An additional [crossing photo](https://commons.wikimedia.org/wiki/File:Pedestrian_crossing.jpg) exceeded 4 MiB and failed the file gate.
- A dimmed road photo passed. A heavily blurred copy failed. The NASA portrait, cat, coffee, rocket and a homepage screenshot were blocked for a roads report. A small scanned page failed the resolution check. Additional samples were from [scikit-image](https://scikit-image.org/docs/stable/api/skimage.data.html) and were used only locally. These calibration examples cannot establish general accuracy. Night scenes, edited photos, off-centre subjects, memes, obstructions and mixed scenes can still be misclassified. The model cannot establish that a repair happened.

## Measured resources

The quantized joint graph was 85.6 MB. Extracting the image tower produced a 40.7 MB graph and about 122 KB of prompt vectors. No PyTorch, TensorFlow, transformer framework or runtime download is needed.

- On the local Windows test worker, first authenticated 400 × 300 photo validation took 1,226.8 ms. The next ten requests had a 57.2 ms median and 47.0–102.2 ms range. This includes loopback HTTP and local PostgreSQL.
- The 16-megapixel JPEG and reconnect run peaked at 282.9 MiB of worker working set. The expanded browser run peaked at 303.4 MiB. Process launch to first healthy response took about 3.24 and 3.12 seconds in the restart test, excluding migration, initial seeding and any cloud wake-up.
- These are observed Windows process values. Render container RSS, Linux image behavior, concurrency, remote database latency and Neon wake time can differ. The 512 MB ceiling still needs a hosted check. Free-tier sleep, bandwidth, compute and storage limits apply. See [the free plan notes](README.md#5-keep-hosting-at-0).

## Synthetic data and safe replacement

The preview snapshot contains 108 scenarios across nine categories and 16 Pune-inspired locality names. These labels do not identify official wards. The initial distribution was 9 assigned, 18 in progress, 9 awaiting verification, 9 disputed, 9 reopened, 45 citizen verified and 9 supervisor closed. All 108 have submission and assignment events. There were 36 transfers, 90 proposed resolutions, 50 recorded breaches and 27 still-overdue cases. The separate escalation flag can coexist with any eligible workflow history.

There were 36 reviews out of 45 verified cases. Fourteen gave four or five stars, for 38.9% satisfaction among respondents and an 80% response rate. The average was 3.06/5. Counts and charts come from database rows. The public view suppresses feedback cohorts, departments, themes and months with fewer than three reviews. Overlapping filters can still reveal differences. Production use would need stronger disclosure controls.

The **original local SQLite** inventory showed IDs 1–20 bearing the previous seed marker. IDs 21–24 had no reliable seed marker. ID 21 was assigned and 22–24 were citizen verified. These are local observations only. Nothing was selected or deleted. Never reuse these IDs as a hosted allowlist.

Start the hosted review with [read-only SQL](docs/inventory.sql), then follow [inventory and backup](docs/operations.md#safe-neon-inventory-and-backup), [dry-run and authorized replacement](docs/operations.md#one-time-data-replacement) and [release and rollback](docs/operations.md#release-and-rollback). The maintenance command never runs on deployment. The live operator must confirm each ID and validate a separate restore before writes.

## Configuration and pending steps

Use [Cloudflare setup](docs/operations.md#configure-cloudflare-turnstile-after-approval). Keep TURNSTILE_ENABLED off until real TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY values are configured privately. TURNSTILE_HOSTNAME defaults to the Render-provided hostname. The API exposes the public site key only. Existing demo credentials and authentication variables are unchanged.

Docker and Podman were unavailable on this PC. Build and test the image on a Docker host before release. Hosted widget keys, real mobile camera behavior, a manual screen-reader audit, broader regional image evaluation, actual Render memory and the hosted data inventory remain open. Some older staff and workspace copy remains in English. No hosted backup was made. Publication, deployment and destructive cleanup require separate authorization.

## File map

- Environment and packaging changed in `.dockerignore`, `.gitignore`, `.env.example`, `Dockerfile`, `backend/alembic.ini`, both backend requirements files and both frontend package manifests. The existing `render.yaml` and start script remain suitable.
- The API changes are in `backend/app/{analytics,auth,catalog,main,models,schemas,seed,workflow}.py`. New modules include `demo_data.py`, `maintenance.py`, `reviews.py`, `turnstile.py` and `vision.py`. The additive migration is `backend/alembic/versions/0002_reviews.py`. Model preparation, weights and licensing are under `scripts/prepare_vision.py` and `backend/vision/`.
- UI changes cover `frontend/src/{Detail,LocationMap,Public,Report,Workspace,main}.tsx`, `api.ts`, `locales.ts` and `style.css`. New files include Challenge, Chart, Feedback, Photos, Pune, messages and round2.css.
- Tests include `backend/tests/{conftest,test_workflow,test_data,test_round2}.py`, `backend/tests/samples/`, `frontend/src/api.test.ts` and both frontend/e2e specs. Results and operator material are in `datasets/evaluation-results.json`, README, PROGRESS, EVALUATION, this report and `docs/{api.md,operations.md,inventory.sql,screens/}`.
