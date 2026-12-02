# Minet Innovation Hub

An innovation hub with an AI-assisted learning platform. Administrators generate a course from their
documents, review and edit what the AI wrote slide by slide, and Minet turns it into narrated lessons.
Colleagues learn from the finished videos, take quizzes and earn certificates.

React + FastAPI + MariaDB/MySQL. Content in the hub itself (challenges, ideas, leaderboard) is illustrative sample data.

> **There is no login.** The app runs as one fixed user (Alex Mwangi) who can do everything, including administration.
> Anyone who can reach the site is an administrator. Put sign-in in front of it before it is reachable by anyone
> you do not trust (see *Hosting*).

## How the pieces fit

```
Browser ──► Minet API (FastAPI, port 8000) ──► MariaDB / MySQL
              │  also serves the built website
              │
   Worker ────┴──► OpenMAIC (port 3000, private)  ──► PostgreSQL     writes the course
   (same code)  ├─► Voice (Kokoro, port 8880, private)               records the narration
                └─► FFmpeg                                           builds the lesson videos
              files: backend/var/storage (uploads, pictures, audio, videos)
```

The **API** answers the browser. The **worker** does the slow jobs in the background: generating courses,
recording narration, building videos, sending reminders. **Both must be running**: without the worker nothing is
generated or recorded, and videos are never updated.

| Part | Where | Required |
|---|---|---|
| Minet API and worker | `backend/` | yes |
| Website | `frontend/` | yes |
| MariaDB 10.4+ or MySQL 8+ | install separately | yes |
| FFmpeg and FFprobe | install separately, on the PATH | for lesson videos |
| Narration voice (Kokoro) | `voice/` | for narration |
| OpenMAIC + PostgreSQL 16 | a separate project, not in this repository | for AI course generation |

Minet only talks to OpenMAIC over HTTP (`OPENMAIC_BASE_URL`) and to the voice over HTTP (`KOKORO_URL`). Keep both on
127.0.0.1. Courses can also be built without them: lessons can be written by hand, and an OpenMAIC export archive can be imported.

## Requirements

- Python 3.11 or newer, Node 20 or newer
- MariaDB or MySQL running, with an account that can create a database
- FFmpeg (`ffmpeg` and `ffprobe` on the PATH, or set `FFMPEG_PATH` and `FFPROBE_PATH`)

## First run (development, Windows)

1. **Backend**
   ```
   cd backend
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env            (then put your database password in .env)
   python init_db.py                 (creates the database, tables and sample data)
   uvicorn app.main:app --reload --port 8000
   ```
2. **Worker** (second terminal, same folder, same environment): `python -m app.jobs.worker`
3. **Website** (third terminal): `cd frontend`, `npm install`, `npm run dev`
4. Open http://localhost:5173

`start-backend.bat` and `start-frontend.bat` do steps 1 and 3.

## Optional services

**Narration voice.** Follow `voice/README.md` (a few commands and a 350 MB model download). Then
`KOKORO_URL=http://127.0.0.1:8880/v1` in `.env` (already the default). `KOKORO_VOICE` sets the default narrator;
administrators can pick another voice per course on the course's *Details* tab.

**AI course generation (OpenMAIC).** A separate project, installed next to this one with its own PostgreSQL. The full
steps, configuration templates and the exact version are in [`deploy/OPENMAIC.md`](deploy/OPENMAIC.md). Then set
`OPENMAIC_BASE_URL=http://127.0.0.1:3000` in `.env`. Course generation shows as unavailable in the studio until this is set.

## Configuration

All settings live in `backend/.env` (copy `backend/.env.example`, which documents every one). Never commit `.env`
and never share it: it holds passwords and API keys. The main groups:

| Group | Settings |
|---|---|
| Database | `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` |
| Site address | `APP_BASE_URL` (used in emails and allowed to call the API), `CORS_ORIGINS`, `SERVE_FRONTEND` |
| Files | `STORAGE_ROOT`, `MAX_UPLOAD_BYTES` |
| AI generation | `OPENMAIC_*`, `XENOVA_ENABLED`, `GEMINI_ENABLED` |
| Videos and voice | `FFMPEG_PATH`, `FFPROBE_PATH`, `KOKORO_URL`, `KOKORO_VOICE`, `AUTO_ASSEMBLE_VIDEOS`, `AUTO_REBUILD_VIDEOS`, `AI_OUTPUT_REVIEW` |
| Review model and pictures | `REVIEW_AI_*`, `GEMINI_IMAGE_*` (paid image generation is off until enabled) |
| Email | `EMAIL_PROVIDER`, `SMTP_*`, `EMAIL_FROM`, `EMAIL_REDIRECT_TO` |

## Database and migrations

- **A new database:** `python init_db.py` creates it, adds the sample data and marks it as up to date.
  `python init_db.py --reset` wipes it and starts again.
- **An existing database after an update:** `alembic upgrade head` (in `backend`). Run it every time you pull new code.

## Hosting

1. Install the requirements above and start MariaDB.
2. `backend`: create the environment, `pip install -r requirements.txt`, create `.env`, run `python init_db.py` once.
3. Build the website: `cd frontend`, `npm ci`, `npm run build`. This creates `frontend/dist`.
4. Set up the voice (`voice/README.md`) and OpenMAIC (`deploy/OPENMAIC.md`) if you use them.
5. Start everything: `powershell -ExecutionPolicy Bypass -File deploy\start-stack.ps1 -OpenMaicDir <folder> -PostgresHome <folder>`.
   It starts the database, PostgreSQL, voice, OpenMAIC, the API and the worker, skipping anything already running
   (details at the top of the script). The API runs without `--reload` and also serves the built website, so no separate
   web server is needed for the pages.
6. Put an HTTPS reverse proxy (IIS, nginx, Apache) in front of port 8000 and set `APP_BASE_URL` to the public address.
7. Make step 5 run when the machine starts (a Task Scheduler task, described at the top of the script), so the API and the
   worker are always up.

Before real use:

- **Sign-in.** Add it. As built, there is none.
- **Secrets.** Create new keys for the server; do not reuse development ones. Never share a filled-in `.env`.
- **Backups.** `python backup.py` (in `backend`) saves the database and every uploaded or generated file into one folder.
  Run it on a schedule and copy the folder off the machine. The git repository contains neither.
- **Sample data.** `init_db.py` adds illustrative challenges and ideas; remove or replace them for real use.

### Moving existing courses to the server

The courses, videos and uploads live in the database and in `backend/var/storage`, not in git.

1. On the old machine: `python backup.py` and copy the whole `minet-<date>` folder it creates.
2. On the new machine, after the setup above but with the API and worker stopped:
   `python restore.py <that folder> --yes` (this replaces the data there, then updates the database to the latest version).
3. Start the API and the worker.

Or skip this and regenerate the courses on the server.

## Lesson videos

Each narrated lesson is built from its slides and narration with FFmpeg: one slide per narration passage, timed to
the audio, with captions and chapters. Slides use the Inter font bundled in `backend/app/media/fonts/`, so a video
looks the same on any operating system. Videos update themselves when the lesson's text, slides, pictures or
narration change, and failed updates are retried in the background.

## Tests

```
cd backend
pytest -q
```

The tests use their own database (`innovation_hub_test`, created with `DB_NAME=innovation_hub_test python init_db.py`),
never call paid services and never reach a real voice or AI server.

## Folders

| Folder | What is in it |
|---|---|
| `backend/app` | API, importer, video and narration code, background worker |
| `backend/migrations` | database migrations (Alembic) |
| `backend/backup.py`, `backend/restore.py` | back up and restore the database and files |
| `backend/tests` | automated tests |
| `frontend/src` | the website |
| `voice/` | the narration voice server |
| `deploy/` | start-up script and OpenMAIC setup (guide and configuration templates) |
