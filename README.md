# UK visa-sponsor job agent

Collects UK job openings **only at employers licensed to sponsor visas**. It sorts them by
field (AI/ML, DevOps/Cloud, Data, Software, Security, and more) and type
(internship, graduate, apprenticeship, full-time, contract), saves them in a database, and
emails you new jobs after every run.

## How it works

1. **Sponsor register.** Downloads the Home Office *Register of licensed sponsors: workers*
   from GOV.UK. The register is updated every working day and lists about 125,000 organisations.
2. **Jobs.** Fetches jobs from:
   - company career boards on Greenhouse, Lever, Ashby, SmartRecruiters and Workable. These need
     no key and include full descriptions. You can add boards in `config.toml`, or run `discover` to find more.
   - Adzuna and Reed keyword search across all UK industries (optional free API keys).
3. **Filter.** Keeps a job only if its employer matches a licensed sponsor on a work route
   (Skilled Worker, Global Business Mobility or Government Authorised Exchange).
4. **Tag.** Assigns a category and job type, and reads the advert's sponsorship wording
   ("we can sponsor visas" or "unable to provide sponsorship"). It also pulls out any
   application email written in the advert.
5. **AI (optional).** Claude writes a 2-3 sentence summary, lists the key skills, judges the
   seniority, and corrects the category for each new job.
6. **Output.** Writes `output/jobs.html` (searchable page), `output/jobs.csv` (opens in Excel) and
   `data/jobs.db` (SQLite). It emails a digest of new jobs. Jobs that are taken down are marked closed.

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # then fill in what you have (all optional)
.venv/bin/python run.py update
open output/jobs.html
```

- **More jobs from all industries:** get free keys from [Adzuna](https://developer.adzuna.com/)
  and [Reed](https://www.reed.co.uk/developers/jobseeker), then add them to `.env`.
- **Email digest:** fill in the `SMTP_*` and `EMAIL_TO` settings. For Gmail, use an
  [App Password](https://myaccount.google.com/apppasswords).
- **Claude summaries:** run `ant auth login` (or set `ANTHROPIC_API_KEY`). This step is skipped
  if neither is set. It sends each new job to the API once (model `claude-opus-5-5`, low effort),
  up to `max_jobs_per_run`.

## Use it in your browser

```bash
.venv/bin/python run.py serve                 # opens http://127.0.0.1:8765
scripts/install_schedule.sh 6                 # or: keep it running in the background, updating every 6 hours
scripts/install_schedule.sh --remove          # stop the background service
```

The page is a chat. Ask in plain English and the agent replies with job cards, a map and counts.

- **Talk to it like a person:** "I'm doing a master's and looking for an internship near Sheffield and
  Manchester". It understands typos in town names, "near" / "within 30 miles" (searches by distance), and
  how you're feeling. When nothing is close it says so and shows the nearest openings with distances.
- **Follow-ups** narrow the last search: "only graduate ones", "widen to 80 km". "All jobs" or "start over" clears it.
- **Descriptions are searched too:** "roles mentioning PyTorch", "jobs involving computer vision". Cards show
  the part of the description that matched. A field search also lists roles whose description is about that
  field even when the title isn't.
- **See where the roles are:** "where are the DevOps jobs?" shows a UK map with a circle per city,
  a city and region breakdown, and how many can be done remotely. Click a city to list its jobs.
- **Check an employer:** "is Monzo a sponsor?" looks it up on today's register.
- **Fetch new jobs:** "search again" or the **Search again** button. Keeps your current filters.
- **Get notified:** press **Notify me about new ones** (or say "notify me"). After each update the new jobs
  are checked against your saved searches; matches appear under the bell and as a Mac notification.
- **Each job shows a stamp** with what the advert says about sponsorship. Click a job for the
  apply link, any apply email, the employer's sponsor licence and the full description.
- Chats are saved in your browser. The old page is still at `/classic`.
- **Without a Claude sign-in**, built-in rules answer. With `ant auth login` (or `ANTHROPIC_API_KEY`),
  Claude answers and uses the same tools (search, map, sponsor check, job details, refresh).
- Locations come from the advert. When an advert names no place, the employer's registered office
  is used and labelled as such. Places are looked up on postcodes.io and cached in `data/places.json`.
- The page is only available on this computer (it listens on 127.0.0.1).

### Changing the page

The chat page is React + Tailwind in `web/`, built into `agent/static/app/`:

```bash
cd web && npm install
npm run dev        # live-reload on http://localhost:5173 (needs run.py serve running)
npm run build      # rebuild what run.py serve shows
```

## Accounts and data

Pages: home page `/`, sign-in `/login`, sign-up `/signup`, and your dashboard `/app`, which opens on your personal **Home**: new jobs since your last visit, best CV matches, saved searches and applications.

**Database.** Accounts, sessions, CVs, applications, saved searches, notifications and chat conversations live in one SQLite database, `data/app.db`. Each person keeps their 50 most recent chats, saved as they change, so they follow your account to any browser.
- It uses WAL mode, so a crash can't leave a half-written file.
- Deleting an account removes everything that belonged to it.
- A consistent copy is saved daily to `data/backups/` and kept for 7 days.

Jobs stay in `data/jobs.db`. The web server opens it read-only; only the updater writes to it.

**Security**
- Passwords are hashed with scrypt; the password itself is never stored. Sessions are random tokens in an HttpOnly, SameSite cookie, and only their hash is stored.
- Sign-in guessing is limited per email (5 tries per 15 minutes) and per network address. These limits survive restarts. Chat, search and update requests are rate-limited too.
- Requests that change data must be JSON from this site's own pages: cross-site requests and HTML form posts are refused. Unknown Host headers are refused, which blocks DNS rebinding.
- Pages send a strict Content Security Policy, and are refused inside frames on other sites. Links from scraped adverts are checked: only http(s) links are kept.
- Request bodies are capped at 256 KB, slow clients time out after 30 seconds, and at most 64 requests are handled at once. Internal errors are logged with a reference code; visitors never see the details.
- The background service restarts the server if it ever stops, and a failed scheduled update never stops later ones.
- Attack tests: `.venv/bin/python -m unittest tests.test_security -v`. They cover access control, account isolation, brute force, CSRF, DNS rebinding, path traversal, SQL injection, malicious links, oversized and garbage input, malformed cookies and load.

**For whoever runs the server**
- Reset a forgotten password: `python run.py reset-password you@example.com`
- List accounts: `python run.py users`

The server listens on 127.0.0.1 only. Before letting others use it, put it behind HTTPS (a reverse proxy that sets `X-Forwarded-Proto: https`) and add your domain to `ALLOWED_HOSTS` in `.env`.

## Hosting on Supabase + Vercel

Locally (no Supabase settings) everything works as described above. With Supabase settings it runs like this:

| Part | Where |
|---|---|
| Sign-up, sign-in, email confirmation, "forgot password" | Supabase Auth |
| Profile/CV, applications, saved searches, notifications, chats | Supabase Postgres (`supabase/migrations/`), row-level security on every table |
| The jobs and the sponsor register | Uploaded by the updater to Supabase Storage (private bucket `snapshots`); the site reads that copy |
| Website and API | Vercel (`vercel.json`, `api/index.py`) |
| Job updates every 6 hours | GitHub Actions (`.github/workflows/update-jobs.yml`, runs `python run.py cloud-update`) |

**Security**
- Each person's data is read with *their own* sign-in token, so Postgres itself refuses other people's rows, even if the app had a bug.
- The database also enforces size limits, at most 30 saved searches and 1,000 applications per person, and keeps only the newest 60 notifications and 50 chats.
- The secret key (`SUPABASE_SERVICE_ROLE_KEY`) is used only by the server and the updater. It is never sent to the browser.

**Set it up (one time)**
1. **Supabase:** create a project at supabase.com. In *SQL Editor*, run the whole of `supabase/migrations/20261222000000_init.sql`. Or with the CLI: `npx supabase link` then `npx supabase db push`.
2. **Supabase → Authentication → URL Configuration:** set *Site URL* to your Vercel address (e.g. `https://your-app.vercel.app`) and add `https://your-app.vercel.app/**` to *Redirect URLs*.
3. **GitHub:** put this folder in a private repository. In *Settings → Secrets and variables → Actions*:
   - add the secrets `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`, plus optionally `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `REED_API_KEY` and `ANTHROPIC_API_KEY`;
   - add the variable `SITE_URL`.

   Then in *Actions → Update jobs* click **Run workflow** once, so the first snapshot exists.
4. **Vercel:** *Add New → Project*, import the repository, and add the environment variables `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` and optionally `ANTHROPIC_API_KEY`. Then deploy.
5. **Move your local data:** sign up on the new site with the same email, then run this on your Mac with the Supabase settings in `.env`: `python run.py cloud-import you@example.com`. It copies your CV, applications, saved searches, notifications and chats. Passwords can't be copied.

On the hosted site there's no "update now" button: the job list refreshes every 6 hours.

**Test against a local Supabase** (Docker): `npx supabase start`, then `.venv/bin/python -m unittest tests.test_cloud -v`. The local settings live in `.env.supabase-local`; the API is on port 55421 and the test mailbox at http://127.0.0.1:55424.

## Get more offers

- **Your profile:** click the round button at the bottom of the left bar and paste your CV. It is saved only on this computer, in `data/profile.json`. Every job then gets a match score: the share of the skills named in the advert that your CV also mentions.
- **Missing skills:** a job's details show the skills you have in green and the ones you're missing in amber. If you've used an amber one, even in a course project, mention it in the advert's own words, because screening tools look for those words.
- **My applications:** press **Save** on a job, then move it through Saved → Applied → Interview → Offer. The chat reminds you about jobs you saved more than 3 days ago and haven't applied to, and about applications you sent more than 2 weeks ago that are due a follow-up. Ask "my applications" at any time. Stored in `data/tracker.json`.
- **Sort by "Best match for my CV"** to see first the jobs where you're strongest.

## Filter while searching

Filters are part of the search. Searches on Adzuna and Reed use only terms for the categories
and job types you pick, plus your location. Jobs that don't match are dropped before anything
else happens, so they are never fetched in full, saved, sent to Claude or emailed. Set them
once in `config.toml` `[filters]`, or for one run on the command line:

```bash
.venv/bin/python run.py update -c ai -c devops -t internship -t graduate -l london
.venv/bin/python run.py update -c data -k python -x senior -x director --hide-no-sponsorship
.venv/bin/python run.py search -c ai -t internship     # instant: query jobs already collected
.venv/bin/python run.py categories                     # list all category / type names
```

Short names work: `ai`, `devops`, `data`, `software`, `cyber`, `mobile`, `intern`, `grad`.
A filtered run doesn't mark other still-listed jobs as closed. Run without filters at any time
to bring everything back.

## Keep it updating

```bash
scripts/install_schedule.sh 6      # macOS: run every 6 hours (and at login)
scripts/install_schedule.sh --remove
# or anywhere: .venv/bin/python run.py loop --hours 6
```

## Commands

| Command | What it does |
|---|---|
| `run.py update [--no-ai] [--no-email]` | One full refresh |
| `run.py discover --limit 2000` | Checks sponsors with tech-sounding names for Greenhouse, Lever and Ashby boards, and saves the ones it finds |
| `run.py discover --filter "health\|pharma" --limit 1000` | Same, for sponsor names matching your regex |
| `run.py sponsor "Company"` | Is this company a licensed sponsor? |
| `run.py stats` | Open jobs by category and type |

## Tuning (`config.toml`)

- `search.terms`: keywords for Adzuna and Reed (AI, DevOps, internships, and so on). Add any field.
- `filters`: categories, job types, locations, keywords, excluded title words and "hide no-sponsorship ads". These are applied during the search.
- `email.categories`: email only some categories.
- `aliases`: when a company's name in job ads differs from its registered name (`"Wise" = "Wise Payments Limited"`).
- `boards`: company career pages to read directly.

## Limits

- The register shows that an employer **can** sponsor. It does not mean that every role is
  sponsored. Check the "sponsorship wording" tag, and confirm with the employer.
- Company names are matched by name only (the register has no company numbers). The registered
  name is shown on every job so you can check it. Fix mismatches with `aliases`.
- Most adverts say to apply through a link, not by email. The agent shows an email only when the
  advert contains one. It never guesses addresses.
- The agent does not scrape LinkedIn, Indeed or Glassdoor, because their terms forbid it.
