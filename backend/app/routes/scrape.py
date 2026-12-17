import asyncio
from fastapi import APIRouter

from app.db import get_conn
from app.models import ScrapeStatusOut
from app.worker.scheduler import is_scrape_running, run_scrape_cycle

router = APIRouter(prefix="/api/scrape", tags=["scrape"])


@router.post("/run")
async def trigger_scrape():
    """Trigger an immediate background scrape of all portals."""
    if is_scrape_running():
        return {"status": "already_running"}
    asyncio.create_task(run_scrape_cycle())
    return {"status": "started"}


@router.get("/status", response_model=ScrapeStatusOut)
def get_scrape_status():
    """Return current worker status and latest scrape run summary."""
    with get_conn() as conn:
        last = conn.execute(
            "SELECT * FROM scrape_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
        companies_count = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        connections_count = conn.execute("SELECT COUNT(*) FROM connections").fetchone()[0]

    return ScrapeStatusOut(
        is_running=is_scrape_running(),
        last_run=dict(last) if last else None,
        companies_count=companies_count,
        connections_count=connections_count,
    )
