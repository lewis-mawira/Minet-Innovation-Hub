# Minet Innovation Hub

React + FastAPI + MySQL. Runs locally, same pattern as the other Minet local stacks.
All content is illustrative dummy data. People sign in with an email and password; an Innovation admin creates the accounts.

The product has three parts that share one sign-in:
- **Innovation Hub**: challenges, ideas and experiments, learning paths, community, knowledge and impact, leaderboards.
- **Innovation Academy**: courses with lessons, assessments and certificates, plus an AI Course Studio for authoring (OpenMAIC is optional).
- **Admin console**: users, an activity log, all ideas, and learning analytics, shown according to role.

## Requirements
- Python 3.11 or newer
- Node 20 or newer
- MySQL 9.7 running locally (8.x also works)

## First run (Windows)
1. **Backend**
   ```
   cd backend
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env          (then put your MySQL password in .env)
   python init_db.py               (creates the innovation_hub database, tables, dummy data and the demo accounts)
   uvicorn app.main:app --reload --port 8000
   ```
2. **Frontend** (second terminal)
   ```
   cd frontend
   npm install
   npm run dev
   ```
3. Open http://localhost:5173 and sign in:

| Account | Email | Password | Role |
|---|---|---|---|
| Admin | `admin@example.com` | `Admin2026Minet` | Innovation admin (must set a new password at first sign-in) |
| Learner | `alex.mwangi@example.com` | `Innovate2026` | Employee |
| Course author | `peter.mutua@example.com` | `Innovate2026` | Course author |
| Learning admin | `amina.hassan@example.com` | `Innovate2026` | Learning admin |

Every other seeded colleague is an Employee with the same password. Change these defaults with `ADMIN_EMAIL`, `ADMIN_PASSWORD` and `DEMO_USER_PASSWORD` in `.env` before running `init_db.py`, and never share a demo with the defaults.

`start-backend.bat` and `start-frontend.bat` do the same steps.

## Everyday commands
| Task | Command (in `backend`) |
|---|---|
| Reset the dummy data to the original state | `python init_db.py --reset` |
| Run all backend tests | `pytest -q` (needs the database seeded; 5 live OpenMAIC tests skip unless configured) |
| Apply schema changes to an existing database | `alembic upgrade head` |
| Create or reset an Innovation admin on an upgraded database | `python create_admin.py you@example.com "Your Name"` |
| API docs | http://localhost:8000/docs |
| Regenerate `schema.sql` | `python export_schema.py` |

The tests add and remove a few rows. Run `python init_db.py --reset` afterwards if you want a clean demo.

## What is in the Hub
Six screens matching the wireframe, plus the pages the wireframe did not design.

| Screen | What works |
|---|---|
| Home | Personal dashboard from the database, Learning and Ideas submitted leaderboard tabs, links to every area |
| Full leaderboard (`/leaderboard`) | Both rankings, your row highlighted |
| Explore challenges | Search plus Source, Horizon and Innovation type filters, empty state |
| Challenge detail (`/explore/:id`) | Background, success, your linked ideas, "Submit an idea for this challenge" |
| Submit an idea | Validation, save draft, resume draft, submit, reference ID, linked challenge |
| My ideas & experiments | Open record changes the selected initiative, drafts can be resumed, edit and resubmit when clarification is needed |
| Learn & connect | Continue learning, recommended paths, mentor request (saved), join or leave the community |
| Learning path (`/learn/paths/:id`) | Mark modules complete, progress feeds Home, Learn and the leaderboard |
| Knowledge & impact | Impact matrix; a benefit shows Validated only if evidence, owner and period all exist (backend rule) |
| Knowledge library (`/knowledge/library/:slug`) | Four sections with sample items |
| Help | Short FAQ |

The top search box searches challenges, your ideas and experiments, learning paths and the library.

Wireframe consistency is enforced by the smoke tests: 40% progress, 18 Nov decision, 2 experiments, 3 next actions, Rank 8 on both leaderboards, 86 / 12 / 4 illustrative activity, NOT VALIDATED status.

## Layout
```
backend/   FastAPI app (app/), seed.py, init_db.py, schema.sql, tests/
frontend/  React + TypeScript + Vite (src/pages, src/components, src/styles)
reference/ Wireframe PNGs, Figma CSS export, supplied logo
docs/      Plans and design notes (if present)
```

## Database
`innovation_hub` on your local MySQL. Tables are created from `backend/app/models.py`; `backend/schema.sql` is generated DDL for reference.
Settings are in `backend/.env`. MySQL 9 uses `caching_sha2_password`, which PyMySQL handles through the `cryptography` package (already in requirements).

## Roles and access
Four roles, each a superset of the one before. Permissions are enforced on the server (`backend/app/security.py`); the interface only hides what you cannot use.

| Role | Can do |
|---|---|
| Employee | Use the Innovation Hub, take Academy courses and assessments, earn certificates |
| Course author | Also create and edit courses, upload materials, generate with AI, import exports |
| Learning admin | Also publish and archive courses, issue and revoke certificates, see learning analytics |
| Innovation admin | Everything, including users, the activity log and all ideas |

- Passwords are hashed with PBKDF2. Five wrong attempts lock the account for 15 minutes. Sessions last 12 hours (`SESSION_HOURS`). Set `COOKIE_SECURE=true` once the site is served over HTTPS.
- New accounts and password resets give a temporary password, shown once, that must be changed at first sign-in.
- Every route requires sign-in except health, sign-in and certificate verification (`/verify/<code>`), which is public on purpose. A test fails if a new route is left unprotected.
- The activity log records sign-ins, ideas, learning, Academy activity (enrolment, lessons, assessments, certificates) and every admin action. It never records passwords.
- Innovation admins are not ranked on the leaderboards.

## Using a database from an earlier version
Give each copy of the app its own database (`DB_NAME` in `backend/.env`). Two versions sharing one database is the usual cause of "I signed in but cannot see the admin console" or an Academy page that errors.

- **Database from the earlier admin-console version (V2) or another older copy:** run `python init_db.py` without `--reset`. It converts the old `admin`/`user` roles, widens `users.role`, adds any missing Academy tables, then compares the schema with the application. Only if they match does it mark the database as up to date. If it lists differences it leaves the database alone: back it up, then use a new `DB_NAME` or `python init_db.py --reset` (erases everything).
- **Database managed with Alembic:** `alembic upgrade head`. Existing people have no password afterwards, so run `python create_admin.py you@example.com` once, then reset passwords from the console.
- The API logs a warning at startup if any account has a role that gives it no permissions.
- Do not run the older V2 code against a database this version has used; its `--reset` cannot drop the Academy tables.
- Passwords with symbols (for example `CIA2026!!`) work in `.env`; they are URL-encoded for you.

## Assets and design notes
- Images are placeholders. The Minet and Centre for Innovation and Analytics logo is `frontend/src/assets/minet-logo-stacked.png`, used on the sidebar, sign-in and certificate verification pages.
- Colours, type and spacing come from the Figma CSS export (see `frontend/src/styles/tokens.css`). Styling is plain CSS (`styles/app.css`) rather than CSS Modules.
- Inter is bundled with the app, so it works offline.
- No em dashes in the interface copy.

## Known limits
- Designed desktop first; navigation collapses behind a menu button on small screens.
- Submitted ideas are locked; only drafts and "Needs clarification" ideas can be edited.
- Leaderboards count all-time dummy data under the "This quarter" label, as the wireframe does with "Sample rankings".
- The Innovation Hub's "next review 18 Nov" date is fixed by the wireframe and is now in the past in the demo data.
- Built and tested against MySQL 8.0 and MariaDB 10.11. It uses standard SQL and no MySQL 9 specific features, but please run `pytest -q` on your 9.7 instance to confirm.
