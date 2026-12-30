# Round 2 operator guide

## Local rehearsal without touching the original data

Start in the project root. The regular README setup remains available. For this PC the isolated preview uses a separate file and the bundled tools. The following commands never use a hosted URL. Use a new filename for a fresh rehearsal. Stop a previous instance on the same port before starting another.

```powershell
$env:Path = "$PWD\.tools\node-v22.16.0-win-x64;$env:Path"
$python = ".\.tools\python\python.exe"
$env:PYTHONPATH = "backend"
$env:APP_ENV = "development"
$env:DEMO_MODE = "1"
$env:TURNSTILE_ENABLED = "0"
$env:EVIDENCE_STORAGE = "database"
$env:DATABASE_URL = "sqlite:///.tools/round2-preview.db"
$env:DEMO_PASSWORD = "CivicTrace2027!"
& $python -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
& $python -m app.bootstrap
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8027
```

Open [the preview](http://127.0.0.1:8027/) and [walkthrough](http://127.0.0.1:8027/demo). Use the public, local-only password in the command with the reserved accounts in the README. The earlier local civictrace.db remains separate. For a standard Python installation use the virtual environment from the README. On Windows, use a current Microsoft Visual C++ 2015–2022 x64 runtime if ONNX reports a DLL import error.

## Configure Cloudflare Turnstile after approval

1. In the [Cloudflare dashboard](https://dash.cloudflare.com/) open **Turnstile → Add widget** on the Free plan. Choose **Managed**. Add just the bare hostname `civictrace-ub1b.onrender.com` to hostname management. Use the actual domain if it has changed. Exclude localhost from production.
2. Copy the public site key and store the secret privately. Open the existing Render service and select **Environment**. Keep the existing Neon URL, JWT key, hosted role passwords, demo flags and all other service settings intact.
3. Add `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`, and `TURNSTILE_HOSTNAME=civictrace-ub1b.onrender.com`. The hostname defaults to Render's [RENDER_EXTERNAL_HOSTNAME](https://render.com/docs/environment-variables) when omitted. Use an explicit value for a custom domain. Keep `TURNSTILE_ENABLED=0` until all settings are ready. Use **Save only** while preparing.
4. When a release is approved, set `TURNSTILE_ENABLED=1` and deploy the reviewed revision. Never use test keys, a VITE secret, or a wildcard hostname in production. The server validates the exact action, hostname and token age and records successful redemptions atomically. The login, register and complaint actions each need their own challenge. Missing keys in enabled mode block protected actions. Keep the previous working settings available for rollback.
5. Check `/api/config` returns only the enabled flag and public site key. In a private browser window verify login, registration, complaint submission, expiry and retry. Inspect the public URL with each intended role. Do not paste secrets or challenge tokens into logs, screenshots or chat.
6. For isolated local widget checks only, set `APP_ENV=development`, `TURNSTILE_HOSTNAME=127.0.0.1`, both [official visible success test keys](https://developers.cloudflare.com/turnstile/troubleshooting/testing/), and enable the widget. The provider uses a fixed test response. Production and Render reject dummy keys. Reset local settings after the check.

The app loads the Cloudflare script only when enabled. Cloudflare receives the widget interaction and token. Photo data stays in CivicTrace. See [widget setup](https://developers.cloudflare.com/turnstile/get-started/widget-management/dashboard/), [explicit rendering](https://developers.cloudflare.com/turnstile/get-started/client-side-rendering/) and [Siteverify](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/).

## Safe Neon inventory and backup

No hosted inventory or cleanup was performed during development. Do not infer eligibility from the `synthetic` flag. The old demo applied it even to manually submitted complaints. The following procedure is for the isolated demo operator after authorization.

1. In the Neon console verify the project, branch and database privately. Run [inventory.sql](inventory.sql) in the SQL editor. It works on the original schema. Share only the necessary IDs, broad states and dates with the team. Examine unclassified complaints privately with their owners. Obtain a written list of each approved ID, including approved legacy fixtures. Leave every uncertain ID out. No range or wildcard is accepted.
2. Arrange a maintenance window. Prevent new writes while taking the final backup and applying an approved plan. Keep the deployed revision and private environment configuration available. Store backups in an encrypted, access-restricted folder outside the repository. They contain password hashes, personal details and evidence.
3. Install PostgreSQL client tools at least as new as the source server. Use the **direct** Neon connection settings, the dashboard role and database, TLS and an interactive password prompt. In PowerShell replace the placeholders privately. Do not put credentials in commands, scripts or PowerShell history.

```powershell
$env:PGSSLMODE = "require"
$backup = "D:\PrivateBackups\civictrace-pre-upgrade.dump"
pg_dump -h DIRECT_NEON_HOST -U ROLE -d DATABASE -W -Fc --no-owner --no-acl -f $backup
if ($LASTEXITCODE -ne 0) { throw "Backup failed" }
pg_restore --list $backup
Get-FileHash -LiteralPath $backup -Algorithm SHA256
```

4. Verify a restore into a **new, empty, disposable local database**. Use a compatible PostgreSQL version and local role. Restore without connecting to Neon. Keep a record of the checksum and compare user counts, complaint IDs, roles, audit counts, resolution counts and evidence lengths with the source. Include feedback if present.

```powershell
$env:PGSSLMODE = "prefer"
createdb -h 127.0.0.1 -U LOCAL_ROLE civictrace_restore_check
if ($LASTEXITCODE -ne 0) { throw "Use a fresh local database name" }
pg_restore -h 127.0.0.1 -U LOCAL_ROLE -d civictrace_restore_check --exit-on-error --no-owner --no-acl $backup
if ($LASTEXITCODE -ne 0) { throw "Restore failed" }
psql -h 127.0.0.1 -U LOCAL_ROLE -d civictrace_restore_check -c "SELECT count(*) FROM users; SELECT count(*) FROM complaints; SELECT count(*) FROM audit_events; SELECT count(*) FROM resolutions; SELECT sum(octet_length(content)) FROM evidence_records;"
```

Do not use `--clean`, drop tables or restore over the live database. Refer to [Neon backup and restore guidance](https://neon.com/docs/import/migrate-from-postgres).

## One-time data replacement

After the approved additive migration to 0002, run the operator CLI in a trusted, private terminal from this application revision. Use a protected environment with the same production settings as Render, including `APP_ENV=production`, `DEMO_MODE=1`, `ISOLATED_DEMO=1`, all role secrets, JWT key and the direct TLS database URL. Use a secure process environment. Do not save production credentials to the project or copy them into a command. Set `PYTHONPATH=backend`. Rehearse on a separate local restore first.

Run the following **read-only** commands, substituting only individually confirmed numeric IDs for the uppercase placeholders. Omit the entire `--ids` option to plan an additions-only run. The report lists each complaint, all related row IDs by table and every missing scenario key.

```powershell
python -m app.maintenance inventory
python -m app.maintenance dry-run --ids ID_ONE ID_TWO
```

Review the output against the allowlist. Obtain separate approval of the exact plan identifier, target and verified backup. **Only then** may an authorized operator run the following one-time write command.

```powershell
python -m app.maintenance apply --ids ID_ONE ID_TWO --confirm PLAN_IDENTIFIER --backup-verified
```

The operation rechecks the plan under a database lock, handles dependent rows before complaints and inserts missing scenarios in one transaction. Existing users, roles, departments and settings remain. Missing reserved fixture accounts are added. Unknown, duplicated, non-demo and current-version IDs are refused. An unapproved or changed plan must be reviewed again. Check the inventory, unrelated IDs, role logins and public totals afterwards. Keep the backup private. The normal startup seeds complaints only when the table is empty. The old online bulk reset no longer deletes data.

## Release and rollback

1. Review the local diff, test results, static assets and notices. Run `docker build -t civictrace-round2 .` on a Docker-capable machine. The Docker build checks model loading. Test a local container against an isolated database. No additional background service, disk, GPU, external AI account or paid API is required.
2. Check whether your existing Render integration auto-deploys on pushes. Keep it paused until the release and database window are approved. After explicit permission, publish the reviewed feature branch, review it on GitHub and merge only with release approval. Use the existing free service and external Neon project. Do not provision a second database automatically.
3. Confirm the backup. Release the approved revision. Startup applies the additive migration and checks overdue work. Check `/api/ready`, `/api/health`, sign-in, complaint preview, registration and the public summary. Run data replacement separately under its own approval. Monitor memory during first image use and watch the free usage dashboards.
4. For application problems, return to the prior working revision and its environment settings, retaining the additive schema. Avoid the old reset button. If a cleanup failed before commit the transaction rolls back. For a committed data mistake, stop writes, restore the verified dump to a separate empty target, check its contents and reconcile later changes before switching DATABASE_URL with approval. Never downgrade away reviews or overwrite the original. Keep the former target until recovery is verified.

## Schema 0003 and local engagement release

Follow [engagement setup and release](engagement.md) for this revision. Keep the database inventory, backup and restore process above. No cleanup command or fixture replacement is part of this release. Leave email and verification off for the initial rollout. A rollback uses the prior application on the retained schema. Do not run a destructive downgrade.
