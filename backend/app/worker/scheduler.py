import asyncio
import json
import logging
from datetime import datetime, timezone
import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.classifier.hybrid import classify_batch_hybrid
from app.config import settings
from app.csv_sync import sync_connections_csv
from app.db import get_conn
from app.gist_sync import backup_to_gist
from app.worker.ats_adapters import ATS_FETCHERS, RawJob
from app.worker.html_scraper import scrape_generic_portal

logger = logging.getLogger(__name__)

_scrape_lock = asyncio.Lock()
_scheduler: AsyncIOScheduler | None = None


def is_scrape_running() -> bool:
    return _scrape_lock.locked()


async def _fetch_company_jobs(portal_url: str, ats_type: str, client: httpx.AsyncClient) -> list[RawJob]:
    fetcher = ATS_FETCHERS.get(ats_type)
    if fetcher:
        try:
            jobs = await fetcher(portal_url, client)
            if jobs:
                return jobs
        except Exception as exc:
            logger.info("ATS adapter %s failed for %s (%s); falling back to HTML scraper", ats_type, portal_url, exc)
    return await scrape_generic_portal(portal_url)


async def run_scrape_cycle(db_path: str | None = None) -> dict:
    """Sync connections.csv, scrape all company portals, classify, and upsert into SQLite."""
    if _scrape_lock.locked():
        return {"status": "already_running"}

    async with _scrape_lock:
        sync_connections_csv(db_path=db_path)
        started_at = datetime.now(timezone.utc).isoformat()
        companies_checked = 0
        new_jobs_found = 0
        errors_count = 0

        with get_conn(db_path) as conn:
            run_cur = conn.execute(
                "INSERT INTO scrape_runs (started_at) VALUES (?)",
                (started_at,),
            )
            run_id = run_cur.lastrowid
            companies = conn.execute(
                "SELECT id, name, portal_url, ats_type FROM companies"
            ).fetchall()

        async with httpx.AsyncClient(follow_redirects=True) as client:
            for comp in companies:
                companies_checked += 1
                now_iso = datetime.now(timezone.utc).isoformat()
                try:
                    raw_jobs = await _fetch_company_jobs(comp["portal_url"], comp["ats_type"], client)
                    classified = classify_batch_hybrid(
                        [{"title": j.title, "snippet": j.snippet} for j in raw_jobs]
                    )

                    with get_conn(db_path) as conn:
                        for raw, res in zip(raw_jobs, classified):
                            existing = conn.execute(
                                "SELECT id FROM jobs WHERE job_url = ?",
                                (raw.job_url,),
                            ).fetchone()
                            if existing:
                                conn.execute(
                                    """
                                    UPDATE jobs
                                    SET title = ?, location = ?, role_tags = ?,
                                        bucket = ?, classification_reason = ?,
                                        posted_at = COALESCE(?, posted_at),
                                        is_active = 1
                                    WHERE id = ?
                                    """,
                                    (
                                        raw.title,
                                        raw.location,
                                        json.dumps(res.role_tags),
                                        res.bucket,
                                        res.reason,
                                        raw.posted_at,
                                        existing["id"],
                                    ),
                                )
                            else:
                                conn.execute(
                                    """
                                    INSERT INTO jobs (
                                        company_id, title, job_url, location, role_tags,
                                        bucket, classification_reason, snippet, posted_at, first_seen_at
                                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                    """,
                                    (
                                        comp["id"],
                                        raw.title,
                                        raw.job_url,
                                        raw.location,
                                        json.dumps(res.role_tags),
                                        res.bucket,
                                        res.reason,
                                        raw.snippet[:600],
                                        raw.posted_at,
                                        now_iso,
                                    ),
                                )
                                new_jobs_found += 1

                        conn.execute(
                            """
                            UPDATE companies
                            SET last_scraped_at = ?, last_status = 'ok', last_error = NULL
                            WHERE id = ?
                            """,
                            (now_iso, comp["id"]),
                        )
                except Exception as exc:
                    errors_count += 1
                    err_msg = f"{type(exc).__name__}: {exc}".strip(": ")
                    logger.warning("Scrape failed for %s: %s", comp["portal_url"], err_msg)
                    with get_conn(db_path) as conn:
                        conn.execute(
                            """
                            UPDATE companies
                            SET last_scraped_at = ?, last_status = 'error', last_error = ?
                            WHERE id = ?
                            """,
                            (now_iso, err_msg[:300], comp["id"]),
                        )

        finished_at = datetime.now(timezone.utc).isoformat()
        with get_conn(db_path) as conn:
            conn.execute(
                """
                UPDATE scrape_runs
                SET finished_at = ?, companies_checked = ?, new_jobs_found = ?, errors_count = ?
                WHERE id = ?
                """,
                (finished_at, companies_checked, new_jobs_found, errors_count, run_id),
            )

        await asyncio.to_thread(backup_to_gist, db_path)

        return {
            "status": "completed",
            "companies_checked": companies_checked,
            "new_jobs_found": new_jobs_found,
            "errors_count": errors_count,
        }


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        run_scrape_cycle,
        "interval",
        minutes=settings.scrape_interval_minutes,
        id="periodic_job_scrape",
        replace_existing=True,
    )
    _scheduler.start()


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
