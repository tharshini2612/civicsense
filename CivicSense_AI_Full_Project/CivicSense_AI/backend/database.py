"""
backend/database.py
---------------------
Database connection & schema setup, built on SQLAlchemy Core so the exact
same query code works against two backends:

  1. SQLite (default) - a single local .db file. Fine for local development,
     but on most cloud hosts (including Render's web services on the free
     tier) the filesystem is EPHEMERAL: every restart, redeploy, or
     scale-to-zero event wipes it clean, so all previously submitted
     complaints silently disappear.

  2. PostgreSQL (recommended for production / Render). Set the DATABASE_URL
     environment variable - Render's own free/paid Postgres add-on gives you
     one automatically - and every complaint survives restarts, redeploys,
     and cold starts, because Postgres stores data on its own persistent
     disk, completely separate from the web service's container.

No code elsewhere needs to know or care which one is active; get_connection()
always returns the same kind of object.
"""

import os
from sqlalchemy import create_engine, text

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SQLITE_PATH = os.path.join(BASE_DIR, "database", "complaints.db")

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

if DATABASE_URL:
    # Render (and most hosts) hand out URLs starting with postgres:// or
    # postgresql://; SQLAlchemy 2.x + psycopg2 wants the explicit
    # postgresql+psycopg2:// scheme.
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
    elif DATABASE_URL.startswith("postgresql://") and "+psycopg2" not in DATABASE_URL:
        DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=5)
    IS_POSTGRES = True
else:
    os.makedirs(os.path.dirname(SQLITE_PATH), exist_ok=True)
    engine = create_engine(f"sqlite:///{SQLITE_PATH}", connect_args={"check_same_thread": False})
    IS_POSTGRES = False


def get_connection():
    """
    Returns a SQLAlchemy Connection. Use as a context manager:

        with get_connection() as conn:
            conn.execute(text("SELECT ..."), {"param": value})
            conn.commit()   # only needed after INSERT/UPDATE/DELETE

    or open one with engine.begin() (auto-commits / auto-rolls-back).
    """
    return engine.connect()


def _ensure_column(table: str, column: str, coltype: str):
    """
    Adds `column` to `table` if it doesn't already exist. Safe to call on
    every startup - used to evolve the schema for existing local .db files
    created before an enhancement was added, without needing a full
    migration tool. Works the same way on SQLite and Postgres.
    """
    try:
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {coltype}"))
    except Exception:
        pass  # column already exists - nothing to do


def init_db():
    id_column = "SERIAL PRIMARY KEY" if IS_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"
    ddl = f"""
        CREATE TABLE IF NOT EXISTS complaints (
            id {id_column},
            complaint_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            location TEXT,
            complaint TEXT NOT NULL,
            category TEXT,
            sentiment TEXT,
            priority TEXT,
            department TEXT,
            status TEXT DEFAULT 'Pending',
            latitude REAL,
            longitude REAL,
            image_path TEXT,
            remarks TEXT,
            duplicate_of TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """
    with engine.begin() as conn:
        conn.execute(text(ddl))

    # --------------------------------------------------------------
    # Enhancement: mobile OTP verification (verified_users table)
    # --------------------------------------------------------------
    verified_users_ddl = f"""
        CREATE TABLE IF NOT EXISTS verified_users (
            id {id_column},
            mobile TEXT UNIQUE NOT NULL,
            otp_verified INTEGER DEFAULT 0,
            verified_at TEXT
        )
    """
    with engine.begin() as conn:
        conn.execute(text(verified_users_ddl))

    # --------------------------------------------------------------
    # Enhancement columns bolted onto `complaints` for fake-complaint
    # detection, resolution-time prediction, and the escalation engine.
    # Added defensively so an existing database.db from before these
    # enhancements upgrades cleanly on next run.
    # --------------------------------------------------------------
    for table, column, coltype in [
        ("complaints", "fake_flag", "INTEGER DEFAULT 0"),
        ("complaints", "fake_confidence", "REAL"),
        ("complaints", "predicted_resolution_days", "INTEGER"),
        ("complaints", "expected_resolution_date", "TEXT"),
        ("complaints", "escalation_level", "TEXT DEFAULT 'None'"),
        ("complaints", "escalated_at", "TEXT"),
    ]:
        _ensure_column(table, column, coltype)
