import logging
import os
import traceback
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, text
from starlette.concurrency import run_in_threadpool

# Load .env before importing modules that read settings at import time
# (auth reads SECRET_KEY, database reads DATABASE_URL).
load_dotenv()

import auth
import models
from config import read_secret
from constants import VERSION
from database import engine, SessionLocal
from middleware import PerformanceMiddleware
from routers import users, items, loans, admin, notes
from services.errors import report_error
from services.notes import add_starting_notes
from services.notifications import send_overdue_reminders
from services.uploads import backfill_thumbnails

logger = logging.getLogger("uvicorn.error")

UPLOAD_DIR = read_secret("UPLOAD_DIR", "uploads")

# Tokens signed with a known key can be forged by anyone, so never run with it.
if auth.SECRET_KEY in ("", "changeme"):
    raise RuntimeError("Set SECRET_KEY (or SECRET_KEY_PATH) before starting the server")

# The Notes tab starts with tips from past gear officers. They're added only
# when the notes table is new, so notes admins delete are never put back.
notes_table_is_new = not inspect(engine).has_table("notes")
models.Base.metadata.create_all(bind=engine)
if notes_table_is_new:
    with SessionLocal() as db:
        add_starting_notes(db)

# ``create_all`` does not alter tables that already exist. Keep additive,
# backwards-compatible fields in sync for installations that upgrade without
# running the optional SQL migration script first.
# These statements are PostgreSQL-only; a SQLite database for local
# development is created fresh by create_all above.
if engine.dialect.name == "postgresql":
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE items ADD COLUMN IF NOT EXISTS image_path VARCHAR"))
        connection.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS name VARCHAR"))
        connection.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS notify_requests BOOLEAN NOT NULL DEFAULT TRUE"))
        connection.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS notify_overdue BOOLEAN NOT NULL DEFAULT TRUE"))
        connection.execute(text("ALTER TABLE loans ADD COLUMN IF NOT EXISTS door_code VARCHAR"))
        connection.execute(text("ALTER TABLE loans ADD COLUMN IF NOT EXISTS locker_codes JSONB"))
        connection.execute(text("ALTER TABLE loans ADD COLUMN IF NOT EXISTS start_date TIMESTAMP"))
        connection.execute(text("ALTER TABLE loans ADD COLUMN IF NOT EXISTS trip JSONB"))
        connection.execute(text("ALTER TABLE notes ADD COLUMN IF NOT EXISTS authors VARCHAR"))
        connection.execute(text("ALTER TABLE notes ADD COLUMN IF NOT EXISTS is_public BOOLEAN NOT NULL DEFAULT FALSE"))
        connection.execute(text("ALTER TABLE gear_groups ADD COLUMN IF NOT EXISTS image_path VARCHAR"))
        connection.execute(text("ALTER TABLE gear_groups ADD COLUMN IF NOT EXISTS group_ids JSONB NOT NULL DEFAULT '[]'::jsonb"))
        # Loans created before the trust-based flow used this intermediate state.
        # They no longer need a locker verification step.
        connection.execute(text("UPDATE loans SET status = 'active' WHERE status = 'pending_verification'"))
        # One-time switch from is_admin/auto_approve flags to a single role. It only
        # runs while the column is missing, so later role changes are never undone.
        # Existing admins become developers so someone can still see the audit log.
        # The old columns are left unused so an older version could still run.
        connection.execute(text("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name='users' AND column_name='role'
                ) THEN
                    ALTER TABLE users ADD COLUMN role VARCHAR NOT NULL DEFAULT 'manual';
                    UPDATE users SET role = CASE
                        WHEN is_admin THEN 'developer'
                        WHEN auto_approve THEN 'auto'
                        ELSE 'manual'
                    END;
                END IF;
            END $$;
        """))
        # Loans awaiting approval used to be given codes; remove any still stored.
        connection.execute(text("UPDATE loans SET locker_codes = NULL, door_code = NULL WHERE status = 'pending_review'"))

# ---------------------------------------------------------------------------
# In-app scheduler: runs inside the FastAPI process, no external cron needed.
# ---------------------------------------------------------------------------
scheduler = BackgroundScheduler()


def run_job(name, job):
    """Run a scheduled job with its own session, reporting any failure."""
    db = SessionLocal()
    try:
        result = job(db)
        if result:
            logger.info(f"[scheduler] {name}: {result}")
    except Exception:
        report_error(f"Scheduled job failed: {name}", traceback.format_exc())
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Close T-wall loans after 24h, and email admins a summary of overdue loans each morning.
    scheduler.add_job(run_job, "interval", minutes=15, args=["T-wall auto-close", loans.run_twall_autoclose])
    scheduler.add_job(run_job, "cron", hour=9, args=["Overdue summary", lambda db: send_overdue_reminders(db, None)])
    # Once, at startup: previews for photos uploaded before v3.1.
    scheduler.add_job(run_job, args=["Thumbnail backfill", lambda db: backfill_thumbnails(UPLOAD_DIR)])
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="Gear Renting API", version=VERSION, lifespan=lifespan)
app.add_middleware(PerformanceMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    """Anything a route didn't handle: log it, email developers, and give the
    browser a plain message instead of a stack trace."""
    route = request.scope.get("route")
    summary = f"{type(exc).__name__} in {request.method} {getattr(route, 'path', request.url.path)}"
    details = "".join(traceback.format_exception(exc))
    await run_in_threadpool(report_error, summary, details)
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong on our side. The developers have been told."},
    )


# Routers first — must be before any catch-all static mounts
app.include_router(users.router)
app.include_router(items.router)
app.include_router(loans.router)
app.include_router(admin.router)
app.include_router(notes.router)


@app.get("/health")
def health():
    return {"status": "ok", "version": VERSION}


# Static mounts last — catch-all, would swallow API routes if mounted first
os.makedirs(UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/", StaticFiles(directory="../frontend", html=True), name="frontend")
