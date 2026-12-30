# School Timetable Generator

A browser-based timetable generator served by a Flask application. The website uses the local Flask/SQLite backend for school sessions, profiles, logos, subscription requests, and builder access. It does not require Google sign-in or Supabase.

## Run locally

Install the Python dependencies:

```powershell
py -m pip install -r requirements.txt
```

Configure builder dashboard credentials in the same PowerShell window where you will run the app:

```powershell
$env:BUILDER_ADMIN_EMAIL = "your-admin@example.com"
$env:BUILDER_ADMIN_PASSWORD = "choose-a-strong-password"
```

Start the web app and API using the project's usual launcher:

```powershell
py time_table_generator.py
```

Before deployment, copy `.env.example` and fill in only the values for your chosen host. Run the local repository check with:

```powershell
py deployment_check.py --target local
```

For Vercel or Azure/Netlify, use `py deployment_check.py --target vercel` or `py deployment_check.py --target azure-netlify` after setting the host environment variables. For Cloudflare D1, use `py deployment_check.py --target cloudflare` after creating the database and updating its ID. To use Netlify as the frontend with a Cloudflare D1 backend, use `py deployment_check.py --target netlify-cloudflare`. These checks verify local configuration only; they cannot create databases or host secrets for you.

The launcher opens [http://127.0.0.1:5000](http://127.0.0.1:5000). Alternatively, run `py school_saas_backend.py` to start the same Flask app without automatically opening a browser. Do not use `py -m http.server` or open `index.html` directly; the frontend and API must be served from Flask. Use `py time_table_generator.py --desktop` only for the legacy desktop interface.

The backend creates `school_saas.db` and a local session-signing key on first run. Keep both files private and back them up. The key is ignored by Git. School accounts use a login-free, persistent browser session; clearing browser data or switching devices creates a new school account.

## School setup and timetables

Schools can open a fixed sample timetable demo without an account. The demo cannot generate or edit timetables and does not include quality settings or the assistant. An active subscription is required to enter the full app. Subscribers can add their school name and PNG, JPG, or WebP logo (up to 2 MB) from **School profile**, select a country and classes, configure school hours, and generate timetables. During timetable setup, they can mark subjects as eligible for double periods and set a daily limit per class. Selected subjects are rotated across teaching days and placed in two adjacent teaching periods, without a break between them. Timetables and schedule settings remain in that browser's local storage; they are not synchronized between devices.

## Subscription requests and builder dashboard

Schools can request the **$2 monthly** or **$20 yearly** plan from the subscription screen. An active plan unlocks the full app; pending, expired, or ended plans do not. Approximate local-currency amounts are shown for Nigeria, Ghana, Kenya, South Africa, and the UK, based on fixed estimated exchange rates; USD remains the plan price, and the builder confirms the final transfer amount. Other countries continue to see the USD price. The app does not collect payment; the builder reviews requests and activates plans manually.

Each plan also has a **Can’t pay online? Pay via transfer / WhatsApp us** option. It creates a pending plan request and opens a WhatsApp message to the builder (`2348081311511`) with the plan and school account details. The school and builder arrange the transfer in WhatsApp; the builder verifies receipt, records it, and manually activates the request from Builders View. A WhatsApp message or transfer claim is not proof of payment.

The public welcome page offers school entry and the sample demo. Builder sign-in is available at `http://127.0.0.1:5000/builder` locally (or your deployed site's `/builder` URL); it is not linked from the public page. After signing in, only the builder sees the **Builders View** menu. It lists schools, recent account/profile/subscription/access activities, and lets the builder block or restore a school and activate or end a requested plan.

Payments are still handled outside the app. In Builders View, record each payment after it is received; the payment report shows logged receipts by school and totals by currency. Those figures are only as complete as the entries recorded here and are not automatically verified against a bank or payment provider. Timetable data itself stays in each school's browser and is not included in the global activity feed. Blocking is enforced by the backend on account requests and checked by active browser sessions periodically. Since school entry is anonymous, someone can clear browser data and create another account.

For an internet-facing deployment, host this Flask app on a Python-capable server with persistent disk storage for SQLite. Use HTTPS, set a long random `SECRET_KEY` and the builder credentials in the server's environment, and set `SESSION_COOKIE_SECURE=true`. Do not expose the Flask development server directly to the public internet; use a production WSGI server and appropriate reverse proxy.

### Cloudflare Workers with D1

Cloudflare Workers can run the Flask API, serve the existing frontend, and store application data in Cloudflare D1. This deployment does not use Supabase or Hyperdrive. Timetable schedules remain in each user's browser storage; D1 stores school accounts, subscription requests, and builder activity.

The frontend and API are deployed together as one Worker. D1 is a separate persistent Cloudflare resource; it cannot safely be bundled into a static site or Worker upload. Netlify is not needed for this deployment.

One-time setup:

1. Install [uv](https://docs.astral.sh/uv/) and Node.js, then authenticate Wrangler with `npx wrangler login`.
2. Ensure `cloudflare/wrangler.jsonc` points to a D1 database in your Cloudflare account. If you need a new database, create it from `cloudflare/` with `npx wrangler d1 create school-timetable-generator` and put its returned ID in that config.
3. Add these Worker secrets in the Cloudflare dashboard, or run the following from `cloudflare/` and enter each value when prompted. Use a unique random signing key and strong builder credentials; do not commit them:

   ```powershell
   uv run pywrangler secret put SECRET_KEY
   uv run pywrangler secret put BUILDER_ADMIN_EMAIL
   uv run pywrangler secret put BUILDER_ADMIN_PASSWORD
   ```

For each deployment, run this single command from the repository root:

```powershell
.\deploy-cloudflare.ps1
```

The script checks the deployment config and Cloudflare login, synchronizes Worker dependencies, applies pending D1 migrations, and deploys the Worker. Verify the deployed Worker URL's `/api/health` endpoint returns JSON with `status: ok` and `database: Cloudflare D1`. The first API request checks the schema and seeds the app's plan records.

For local preview, copy `cloudflare/.dev.vars.example` to `cloudflare/.dev.vars`, replace its example values, then run `uv sync`, `npx wrangler d1 migrations apply 00000000-0000-0000-0000-000000000001 --local --config wrangler.local.jsonc`, and `uv run pywrangler dev --config wrangler.local.jsonc` from `cloudflare/`.

The Wrangler asset rules include only the root `index.html`; application source, local databases, secrets, and repository files are not published as static assets. The Cloudflare Worker project is isolated under `cloudflare/` because PyWrangler cannot build alongside the existing root `requirements.txt`. Local development with `py time_table_generator.py` and the existing Vercel/Azure deployment paths remain available.

### Azure App Service (Linux)

For a small, single-instance deployment, create a Linux App Service using a supported Python runtime and deploy this repository. Set the startup command to:

```bash
gunicorn --bind=0.0.0.0 --workers=1 wsgi:app
```

`wsgi.py` initializes the database for the production server. Configure these App Service environment variables:

- `SCHOOL_SAAS_DB_PATH=/home/data/school_saas.db` — stores SQLite under App Service's persistent `/home` storage; the app creates the containing directory.
- `SECRET_KEY` — a long, randomly generated secret. Set this in App Service settings, never in source control.
- `FLASK_ENV=production` — requires `SECRET_KEY` to be set.
- `BUILDER_ADMIN_EMAIL` and `BUILDER_ADMIN_PASSWORD` — credentials for the builder dashboard.
- `SESSION_COOKIE_SECURE=true` — sends session cookies only over HTTPS.

Keep the app to one instance while using SQLite, confirm persistent storage is enabled, and arrange database backups. SQLite data on one instance is not suitable for scaling out or high availability; use a managed database such as PostgreSQL for that. Timetable schedules remain in each user's browser storage and do not synchronize across devices.

## Timetable features

- Generate timetables for one class or multiple school sections.
- Configure school start time, lesson durations, and breaks separately for each weekday.
- Generate separate exam and test schedules.
- Preview, print, and export timetables as CSV.
- Use the local rule-based timetable assistant; it does not send school data to an AI service.

The Flask backend also exposes tenant-aware APIs for schools, classes, teachers, subjects, school settings, and timetable versions. `GET /api/health` reports server/database availability.

### Deploying the frontend to Netlify

Netlify serves the static frontend; it does not run this Flask application. You can host the API on Azure App Service, or deploy the Cloudflare Worker with D1 described above and point Netlify's `/api/*` proxy to the Worker URL (for example, `https://<worker-name>.<account>.workers.dev/api/:splat`). The Cloudflare option does not require Supabase. Alternatively, deploy the Worker by itself: it serves both the frontend and API, so Netlify is not needed. The browser continues to call same-origin `/api/...` URLs; Netlify proxies those requests to the backend, preserving the existing session-cookie flow without enabling cross-origin credentials.

1. If using Azure, apply [`supabase/migrations/20261116170000_timetable_app_schema.sql`](./supabase/migrations/20261116170000_timetable_app_schema.sql) in Supabase. If using Cloudflare, complete the D1 setup above instead; no Supabase project is needed.
2. If using Azure, deploy the Flask backend to a Linux Azure App Service using the startup command below. In App Service settings, set `DATABASE_URL` to the Supabase PostgreSQL connection string, `SECRET_KEY` to a long random value, `FLASK_ENV=production`, `SESSION_COOKIE_SECURE=true`, and `BUILDER_ADMIN_EMAIL` / `BUILDER_ADMIN_PASSWORD`. Keep these values in the host's environment settings, never in Git. For Cloudflare, deploy the D1-backed Worker and configure its secrets as described above.

   ```bash
   gunicorn --bind=0.0.0.0 --workers=1 wsgi:app
   ```

3. Before deploying to Netlify, replace `YOUR-API-HOST` in [`netlify.toml`](./netlify.toml) with the Azure App Service or Cloudflare Worker hostname (without a trailing slash). The `/api/*` rewrite proxies API requests; `/builder` serves the frontend route. Run `py deployment_check.py --target azure-netlify` for Azure or `py deployment_check.py --target netlify-cloudflare` for Cloudflare.
4. Import this repository into Netlify and select the `netlify-publish` branch. Set the publish directory to the repository root (`.`) and leave the build command empty.
5. Verify `https://<your-netlify-site>/api/health` returns `status: ok` and the database name for your backend (`Cloudflare D1` or `Supabase PostgreSQL`). Then test school sign-in, builder sign-in, and data changes.

API responses include `Cache-Control: no-store` so personalized school and builder data is not cached by the proxy. The Netlify API target is a public hostname, not a secret; database credentials and signing keys belong only in Azure App Service settings.

### Deploying from GitHub to Vercel with Supabase

Vercel runs Flask as a Python Function, so the existing `wsgi.py` is the app entry point. Production data must use Supabase PostgreSQL; Vercel's function filesystem is not persistent, so do not deploy with the local SQLite database.

1. In Supabase, run [`supabase/migrations/20261116170000_timetable_app_schema.sql`](./supabase/migrations/20261116170000_timetable_app_schema.sql) in the SQL Editor. This creates the app's tables in the private `timetable` schema, separate from the existing public Supabase tables.
2. Push this repository to GitHub and import it from [Vercel](https://vercel.com/new). Use the repository root and let Vercel detect the Flask app; no build command or output directory is needed.
3. In Vercel Project Settings, add these environment variables for Preview and Production:
   - `DATABASE_URL` — the Supabase PostgreSQL connection string. Use the Supabase pooler connection string for serverless deployments; keep it secret.
   - `SECRET_KEY` — a long random secret, kept out of GitHub.
   - `FLASK_ENV=production`
   - `SESSION_COOKIE_SECURE=true`
   - `BUILDER_ADMIN_EMAIL` and `BUILDER_ADMIN_PASSWORD`
4. Deploy and verify `https://<your-project>.vercel.app/api/health` returns `status: ok` and `database: Supabase PostgreSQL`.

Vercel deploys GitHub pushes automatically. The application database stays in Supabase; files under `supabase/functions/` are Supabase Edge Functions and are not deployed by Vercel. Timetable schedules remain in each user's browser storage and do not synchronize across devices.
# Timetablegenerator