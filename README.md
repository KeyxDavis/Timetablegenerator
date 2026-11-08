# School Timetable Generator

A browser-based timetable generator with Supabase email/password authentication, private school profiles and logos, timetable previews, CSV export, and print support.

## Prepare a school timetable

After signing in, select your country to load the matching class names. Nigeria uses Primary 1–6, JS1–3, and SS1–3; the other listed countries use Grade 1–12. Prepare one selected class, the primary section, junior secondary, senior secondary, all secondary classes, or all classes. Before entering subjects, set the number of arms for each selected grade. Each arm becomes a separate class with its own subject list. Choose the teaching days before generating.

For multi-class timetables, the generator assigns different subjects to each class during the same teaching period. If the class subject lists do not allow a clash-free assignment, generation stops and asks you to add distinct subject choices or prepare a smaller section. Timetables and subject lists are saved in browser storage for the signed-in user on that device.

Use **Set school hours** to configure each weekday separately: choose its school start time, number of lessons, each lesson's duration, and any short breaks or lunch with their placement and duration. No lesson times, durations, or breaks are pre-filled; configure and save hours for each teaching day you select before generating a timetable. The generator uses that day's schedule and shuffles subjects into its lesson slots. Schedule settings are saved separately for each signed-in user in that browser and are retained when timetable data is cleared.

Use **Print** for a school-branded weekly timetable with days as rows and classes or departments as columns. Timetables with more than three classes continue on additional sheets to keep the schedule readable. In the print dialog, choose landscape orientation for the intended layout.

The in-app timetable assistant provides local, rule-based help for setup, class arms, school hours, subjects, and clash-free generation. It does not send questions or school data to an external AI service.

## Supabase setup

1. Create a Supabase project.
2. In the Supabase SQL Editor, run [`supabase/setup.sql`](./supabase/setup.sql). This creates the school profile table, a private school-logo bucket, and per-user row/storage policies.
3. Copy your project's **Project URL** and **publishable key** (the `anon` key on older projects) into [`supabase-config.js`](./supabase-config.js). The browser key is public by design; never put a `service_role` or secret key in this app.
4. In **Authentication → URL Configuration**, set the Site URL to your hosted site URL. Add your local development URL (for example `http://localhost:8000/**`) and deployed URL to the Redirect URLs list.
5. In **Authentication → Providers → Email**, enable email/password sign-in. If email confirmation is enabled, configure email delivery and have users confirm their address before signing in.

Users create an account from the sign-in screen. On their first successful sign-in, they must enter their school name and upload a PNG, JPG, or WebP logo (maximum 2 MB). Their profile and logo are saved to Supabase and can be updated later using **School profile**. Sign-in sessions persist across page reloads until the user signs out.

## Run locally

There are now two layers in this project:

1. The static browser timetable app remains available via the legacy entry point.
2. A new Flask SaaS backend foundation is available for tenant-aware school management, subscriptions, classes, teachers, subjects, and timetable versions.

Run the static app:

```powershell
py time_table_generator.py
```

By default, the app is available at `http://127.0.0.1:8000`.

Run the SaaS backend:

```powershell
py school_saas_backend.py
```

The backend API listens on `http://127.0.0.1:5000` by default.

The backend creates a local SQLite database automatically on first start: `school_saas.db`.

You can test the API with endpoints such as:

- `GET /api/health`
- `POST /api/auth/register-school`
- `POST /api/auth/login`
- `GET /api/plans`
- `GET /api/classes`
- `POST /api/classes`

The app must be served over HTTP; Supabase authentication and email redirects are not supported reliably from a `file://` URL. You can also use `py -m http.server 8000` if you only need to serve the static files.

If you want to test the timetable workflow without configuring Supabase, use the `Continue in demo mode` button on the sign-in screen or open `http://localhost:8000/?demo=1`. Demo mode stores its timetable locally in the browser and lets you test the country, class, and clash-aware timetable flow immediately.

## Deploy

This is a static site with no build step or application server. To deploy it with Vercel:

1. Import the app's GitHub repository into Vercel and select the `Other` framework preset.
2. Leave the root directory as the repository root, and leave the build command and output directory empty.
3. Deploy. Vercel serves `index.html` from the repository root; the legacy `Timetable.html` address redirects to it.

The `.vercelignore` file keeps the unused Python backend, local SQLite database, and setup SQL out of the website deployment. The `.gitignore` file also prevents the local database and Python cache files from being committed. Configure Supabase authentication with the deployed site URL as described above.

## Data and privacy

Supabase stores user accounts, school names, and private school logos. Row-level security and storage policies restrict each account to its own profile and logo. Generated timetable data remains in browser local storage, isolated by signed-in user on that device; it is not synced across devices. Users can export their timetable as CSV.
