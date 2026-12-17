import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import settings


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    portal_url TEXT NOT NULL UNIQUE,
    ats_type TEXT NOT NULL DEFAULT 'generic',
    last_scraped_at TEXT,
    last_status TEXT NOT NULL DEFAULT 'pending',
    last_error TEXT
);

CREATE TABLE IF NOT EXISTS connections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    relation TEXT NOT NULL,
    company_id INTEGER NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    UNIQUE(name, company_id),
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    job_url TEXT NOT NULL UNIQUE,
    location TEXT NOT NULL DEFAULT '',
    role_tags TEXT NOT NULL DEFAULT '[]',
    bucket TEXT NOT NULL CHECK (bucket IN ('relevant', 'on_the_border', 'out_of_range')),
    classification_reason TEXT NOT NULL DEFAULT '',
    snippet TEXT NOT NULL DEFAULT '',
    posted_at TEXT,
    first_seen_at TEXT NOT NULL,
    user_status TEXT NOT NULL DEFAULT 'new'
        CHECK (user_status IN ('new', 'saved', 'asked_referral', 'applied', 'ignored')),
    is_active INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_jobs_bucket ON jobs(bucket);
CREATE INDEX IF NOT EXISTS idx_jobs_posted_at ON jobs(posted_at DESC, first_seen_at DESC);

CREATE TABLE IF NOT EXISTS scrape_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    companies_checked INTEGER NOT NULL DEFAULT 0,
    new_jobs_found INTEGER NOT NULL DEFAULT 0,
    errors_count INTEGER NOT NULL DEFAULT 0
);
"""


def init_db(db_path: str | None = None) -> None:
    """Initialize SQLite database tables and indexes."""
    target = Path(db_path or settings.sqlite_db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(target) as conn:
        conn.executescript(SCHEMA_SQL)


@contextmanager
def get_conn(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with Row factory and foreign keys enabled."""
    target = db_path or settings.sqlite_db_path
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
