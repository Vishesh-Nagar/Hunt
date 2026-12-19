import json
import logging
from datetime import datetime, timezone
import httpx

from app.config import settings
from app.db import get_conn

logger = logging.getLogger(__name__)

SNAPSHOT_FILENAME = "hunt_snapshot.json"


def _is_configured() -> bool:
    return bool(settings.github_gist_token.strip() and settings.github_gist_id.strip())


def export_snapshot(db_path: str | None = None) -> dict:
    """Export jobs and company scrape status (without personal connection PII) to a dict."""
    with get_conn(db_path) as conn:
        company_rows = conn.execute(
            "SELECT portal_url, last_scraped_at, last_status, last_error FROM companies"
        ).fetchall()
        job_rows = conn.execute(
            """
            SELECT j.title, j.job_url, j.location, j.role_tags, j.bucket,
                   j.classification_reason, j.snippet, j.posted_at,
                   j.first_seen_at, j.user_status, j.is_active,
                   c.portal_url AS company_portal_url
            FROM jobs j
            JOIN companies c ON c.id = j.company_id
            """
        ).fetchall()
        run_rows = conn.execute(
            """
            SELECT started_at, finished_at, companies_checked, new_jobs_found, errors_count
            FROM scrape_runs
            ORDER BY id DESC
            LIMIT 10
            """
        ).fetchall()

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "companies": [dict(r) for r in company_rows],
        "jobs": [dict(r) for r in job_rows],
        "scrape_runs": [dict(r) for r in reversed(run_rows)],
    }


def import_snapshot(snapshot: dict, db_path: str | None = None) -> int:
    """Restore jobs and scrape metadata from a snapshot dict into SQLite."""
    restored = 0
    with get_conn(db_path) as conn:
        for comp in snapshot.get("companies", []):
            conn.execute(
                """
                UPDATE companies
                SET last_scraped_at = COALESCE(?, last_scraped_at),
                    last_status = COALESCE(?, last_status),
                    last_error = ?
                WHERE portal_url = ?
                """,
                (
                    comp.get("last_scraped_at"),
                    comp.get("last_status"),
                    comp.get("last_error"),
                    comp.get("portal_url"),
                ),
            )

        company_map = {
            r["portal_url"]: r["id"]
            for r in conn.execute("SELECT id, portal_url FROM companies").fetchall()
        }

        for job in snapshot.get("jobs", []):
            company_id = company_map.get(job.get("company_portal_url", ""))
            if not company_id:
                continue
            conn.execute(
                """
                INSERT INTO jobs (
                    company_id, title, job_url, location, role_tags,
                    bucket, classification_reason, snippet, posted_at,
                    first_seen_at, user_status, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_url) DO UPDATE SET
                    user_status = excluded.user_status,
                    bucket = excluded.bucket,
                    is_active = excluded.is_active
                """,
                (
                    company_id,
                    job["title"],
                    job["job_url"],
                    job.get("location", ""),
                    job.get("role_tags", "[]"),
                    job["bucket"],
                    job.get("classification_reason", ""),
                    job.get("snippet", ""),
                    job.get("posted_at"),
                    job["first_seen_at"],
                    job.get("user_status", "new"),
                    job.get("is_active", 1),
                ),
            )
            restored += 1

        existing_runs = conn.execute("SELECT COUNT(*) FROM scrape_runs").fetchone()[0]
        if existing_runs == 0:
            for run in snapshot.get("scrape_runs", []):
                conn.execute(
                    """
                    INSERT INTO scrape_runs (
                        started_at, finished_at, companies_checked, new_jobs_found, errors_count
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        run["started_at"],
                        run.get("finished_at"),
                        run.get("companies_checked", 0),
                        run.get("new_jobs_found", 0),
                        run.get("errors_count", 0),
                    ),
                )

    return restored


def backup_to_gist(db_path: str | None = None) -> bool:
    """Upload current SQLite snapshot to the configured private GitHub Gist."""
    if not _is_configured():
        return False

    try:
        snapshot = export_snapshot(db_path)
        headers = {
            "Authorization": f"Bearer {settings.github_gist_token.strip()}",
            "Accept": "application/vnd.github+json",
        }
        payload = {
            "files": {
                SNAPSHOT_FILENAME: {
                    "content": json.dumps(snapshot, ensure_ascii=False)
                }
            }
        }
        url = f"https://api.github.com/gists/{settings.github_gist_id.strip()}"
        with httpx.Client(timeout=20.0) as client:
            resp = client.patch(url, headers=headers, json=payload)
            resp.raise_for_status()
        logger.info("Backed up %d jobs to GitHub Gist", len(snapshot["jobs"]))
        return True
    except Exception as exc:
        logger.warning("GitHub Gist backup failed: %s", exc)
        return False


def restore_from_gist_if_empty(db_path: str | None = None) -> int:
    """Restore SQLite from private GitHub Gist on startup if jobs table is empty."""
    if not _is_configured():
        return 0

    with get_conn(db_path) as conn:
        job_count = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    if job_count > 0:
        return 0

    try:
        headers = {
            "Authorization": f"Bearer {settings.github_gist_token.strip()}",
            "Accept": "application/vnd.github+json",
        }
        url = f"https://api.github.com/gists/{settings.github_gist_id.strip()}"
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(url, headers=headers)
            resp.raise_for_status()
            gist_data = resp.json()
            file_info = (gist_data.get("files") or {}).get(SNAPSHOT_FILENAME)
            if not file_info:
                return 0
            if file_info.get("truncated") and file_info.get("raw_url"):
                raw_resp = client.get(file_info["raw_url"], headers=headers)
                raw_resp.raise_for_status()
                content = raw_resp.text
            else:
                content = file_info.get("content") or ""

        if not content.strip():
            return 0

        snapshot = json.loads(content)
        restored = import_snapshot(snapshot, db_path)
        logger.info("Restored %d jobs from GitHub Gist", restored)
        return restored
    except Exception as exc:
        logger.warning("GitHub Gist restore failed: %s", exc)
        return 0
