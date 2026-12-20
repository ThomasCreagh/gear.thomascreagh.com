# Gear Renting Website

A web-based gear borrowing and return system for [gear.thomascreagh.com](https://gear.thomascreagh.com). Members browse the gear, start loans for Trinity Wall or outdoor trips, log what they take, and return it to physical lockers with a photo. Admins manage accounts, approve loans and look after the catalogue.

**Version 3.3.** The version is shown in the nav. Bump it on every significant release in three places: `VERSION` in `backend/constants.py`, `VERSION` in `frontend/static/constants.js`, and the `?v=` on script and stylesheet links (so browsers fetch the new files).

---

## Features

- Five account levels deciding which loans start automatically (see below)
- Trinity Wall and outdoor loans; outdoor loans ask where, who with and what climbing
- Locker and door codes shown once a loan is active (straight away, or when an admin approves it)
- Return photo required for each locker on outdoor loans
- Photos get a small preview on upload for fast lists; click one to see it full size
- Email to admins when a loan needs approval, and a daily overdue summary (each admin chooses)
- Random passwords by email; self-service reset by emailed link (rate limited)
- Notes with authors, starting with advice from past gear officers. Admins write them; notes marked public
  also appear on the members' Notes page
- Audit log of every action (developers only)
- Unexpected server errors are logged and emailed to developers

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI |
| Database | PostgreSQL (SQLite for tests) |
| Auth | JWT (PyJWT), bcrypt password hashes |
| Email | smtplib (self-hosted SMTP), sent in a background thread |
| Frontend | HTML, CSS, vanilla JS, no build step |

---

## Project Structure

```
backend/
├── main.py              # App entry, startup migrations, scheduler, error handler
├── models.py            # SQLAlchemy tables
├── schemas.py           # Pydantic request/response models
├── constants.py         # Lockers, categories, roles, VERSION
├── auth.py              # JWT, password hashing, permission checks
├── mailer.py            # Email templates and sending
├── clock.py             # utcnow() helper
├── routers/             # users (auth), items, loans, admin
├── services/            # inventory, notifications, uploads, errors
└── tests/               # unittest suites (SQLite, no email)
frontend/
├── index.html           # Login
├── reset.html           # Forgot password / get a new password
├── gear.html            # Browse gear
├── myloans.html         # Start, log and return loans
├── about.html           # How it works
├── admin.html           # Admin panel
└── static/              # style.css, api.js (fetch + helpers), nav.js, constants.js
```

---

## Account levels

| Level | T-wall loans | Outdoor loans | Admin panel | Audit log, error emails |
|---|---|---|---|---|
| Manual (default) | need approval | need approval | | |
| Auto T-wall | start automatically | need approval | | |
| Auto all | start automatically | start automatically | | |
| Admin | start automatically | start automatically | yes | |
| Developer | start automatically | start automatically | yes | yes |

Only developers can grant or remove the Developer level, and nobody can change their own level or lock themselves. Locking is a manual admin action: a locked member can still see and return loans but can't start or change them.

---

## User Flows

### Account creation
1. Member goes to Tom in person with TCD card and email address
2. An admin creates the account and picks its level
3. A random password is emailed to the member

### Password reset
1. "Forgot password?" on the login page, enter email; the response is the same whether or not the account exists
2. A single-use link (valid 1 hour) is emailed; each account gets at most 3 per hour
3. Pressing the button on the link's page emails a new random password; the old one works until then
4. Admins can also reset a password from the Users tab

### Borrowing
1. My Loans → Start a Loan → accept the safety note
2. **Trinity Wall**: one tap; closes itself after 24 hours if not returned
3. **Outdoor**: choose lockers, first and last day (both included, max 14 days) and answer the trip questions
4. Loans that start automatically show the codes; others email opted-in admins with the details and wait for approval.
   Approving gives the borrower the codes; approving or denying emails the borrower.
   **Cancel** denies a request without emailing them
5. The member logs each item taken by tag, name or gear group

### Returning
1. Put the gear back, upload a photo of each locker used (outdoor loans), press Confirm Return
2. Item availability updates immediately. An item is available only when no active loan holds it,
   so admins can't mark an item in while it is on a loan

### Overdue
A loan is due at the end of its last booked day. Each morning at 9:00, admins who opted in get one email listing every overdue loan; they decide whether to contact the borrower. The "Email overdue summary now" button sends it on demand.

---

## API Overview

| Method | Endpoint | Who | Description |
|---|---|---|---|
| POST | `/auth/login` | anyone | Login, returns JWT |
| GET | `/auth/me` | member | Current account |
| POST | `/auth/forgot-password` | anyone | Email a reset link (rate limited) |
| POST | `/auth/reset-password` | anyone with link | Email a new random password |
| GET | `/items`, `/items/groups` | member | Active gear and groups |
| POST | `/loans` | unlocked member | Start a loan |
| PUT | `/loans/{id}` | unlocked member | Log items taken |
| POST | `/loans/{id}/gear-groups/{group}` | unlocked member | Add a whole group |
| POST | `/loans/{id}/photos` | member | Upload a return photo |
| POST | `/loans/{id}/return` | member | Return a loan |
| GET | `/loans/my` | member | Own loans |
| POST | `/loans/{id}/approve`, `/deny` | admin | Decide a request (`/deny?notify=false` skips the email) |
| POST | `/loans/{id}/admin-toggle-return` | admin | Mark returned / not returned |
| GET, POST | `/admin/users` | admin | List / create accounts |
| PUT | `/admin/users/{id}`, `/role` | admin | Edit details / level |
| POST | `/admin/users/{id}/lock`, `/reset-password` | admin | Lock or unlock / email new password |
| PUT | `/admin/notifications` | admin | Own email choices |
| GET | `/admin/loans` | admin | All loans with trip answers and photos |
| GET, POST | `/admin/locker-code` | admin | Locker codes |
| POST | `/admin/check-overdue` | admin | Email the overdue summary now |
| GET, POST, PUT, DELETE | `/admin/notes` | admin | All notes, public and private |
| GET | `/notes` | logged in | Public notes |
| GET | `/admin/audit-log` | developer | Recent actions |

---

## Setup

### Backend

```bash
nix develop        # or: pip install -r backend/requirements.txt
cd backend
uvicorn main:app --reload
```

The server refuses to start without a real `SECRET_KEY`. On startup it adds any missing columns to an existing PostgreSQL database (`scripts/migrate.sql` has the same statements). Upgrading from v2 makes existing admins Developers and auto-approve members "Auto all".

### Environment variables

Each can also be given as `NAME_PATH` pointing at a file (agenix style).

```
DATABASE_URL=postgresql://user:password@localhost/gear
SECRET_KEY=a-long-random-string      # required
SMTP_HOST=your-mail-server.com       # empty turns email off
SMTP_PORT=587
SMTP_USER=gear@thomascreagh.com
SMTP_PASS=your-password
UPLOAD_DIR=uploads
MAX_LOAN_DAYS=14
```

### Frontend

No build step: FastAPI serves `frontend/` directly.

To look at the pages without a database, `python3 scripts/preview_server.py` serves them with fake data
on port 8765 (standard library only; nothing is saved). A local (git-ignored) `.claude/launch.json`
entry running this script lets Claude Code start it and check UI changes in its browser pane.

---

## Tests

```bash
nix flake check
```

Runs the backend `unittest` suites and the Node frontend tests inside Nix's build sandbox. New files must be `git add`ed before Nix can see them. Without Nix:

```bash
python -m unittest discover -s backend/tests -v
node --test frontend/tests/loans.test.cjs
```

---

## Security Notes

- Never commit `.env`; rotating `SECRET_KEY` signs everyone out
- Uploads are accepted only when the file's contents are a JPEG, PNG, WebP or GIF, up to 15 MB,
  that Pillow can decode (60 megapixels max). Previews are saved to `uploads/thumbs/`, and any missing
  ones are made in the background at startup
- Typed-in text is escaped before it is shown on a page or in an email

## Performance and verification

The server still installs dependencies with `pip install -r backend/requirements.txt`.
No frontend build step, Node runtime, or uv installation is required to serve the app.

Loan actions now update the page from the saved loan returned by the API instead
of refetching loans, items, and groups after every action. Opening My Loans starts
its independent requests together. Item availability on the page is updated for
the affected loan; the backend still validates availability before accepting gear.
Changes made by other users are fetched on page reload, rather than through live
inventory subscriptions. Existing photo/return response fields are preserved, and
the frontend falls back to refetching when talking to an older backend.

Backend query changes:

- My Loans fetches photos in batches instead of separately for every loan.
- The admin loan list joins borrowers and batches photos and item lookups.
- Item edits fetch changed items together; returns and automatic closures update
  availability in batches. Additions lock item rows on PostgreSQL while validating.
- Locker code lookup selects the latest codes together, including the door code.
- Nested gear groups and overdue reminders batch their related record lookups.
- Catalogue responses use gzip when the client supports it. Uploaded photos and
  responses containing locker codes or credentials are not compressed by the app.

With a local fixture of 12 loans, list queries (excluding authentication) fell from
13 to 2 for My Loans and from 16 to 3 for the admin list. Returning 20 items uses
one item UPDATE. These are query-count checks, not production latency benchmarks;
SQLAlchemy may split very large photo batches into multiple queries.

Responses include `Server-Timing: app;dur=...` in milliseconds. Compare this header
in the browser's Network panel with the overall request duration after restarting
the backend. It measures time inside the application up to response headers,
including request parsing and database work; it excludes subsequent response
transfer and time spent outside the app, such as proxy queues and network travel.

Tests use an isolated SQLite database and temporary uploads, with no real email
delivery (see [Tests](#tests)). PostgreSQL locking behaviour and live server
latency need deployment verification.

Emails are sent from a background thread, so requests no longer wait on SMTP. They
are not queued durably: an email in flight when the server stops is lost. Database
indexes and hosting/network latency should be investigated against the deployed
database if server timings remain high.

mostly written by ai
