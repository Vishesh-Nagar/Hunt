import csv
from pathlib import Path
from urllib.parse import urlparse

from app.config import settings
from app.db import get_conn


def detect_ats_type(portal_url: str) -> str:
    """Infer ATS provider from a career portal URL."""
    host = urlparse(portal_url).netloc.lower()
    path = urlparse(portal_url).path.lower()
    if "greenhouse.io" in host:
        return "greenhouse"
    if "lever.co" in host:
        return "lever"
    if "ashbyhq.com" in host:
        return "ashby"
    if "smartrecruiters.com" in host:
        return "smartrecruiters"
    if "workday" in host or "myworkdayjobs" in host:
        return "workday"
    if "greenhouse" in path:
        return "greenhouse"
    return "generic"


def sync_connections_csv(
    csv_path: str | None = None,
    db_path: str | None = None,
) -> dict[str, int]:
    """Read connections.csv and upsert companies and connections into SQLite."""
    path = Path(csv_path or settings.connections_csv_path)
    if not path.exists():
        return {"companies_synced": 0, "connections_synced": 0}

    companies_synced = 0
    connections_synced = 0

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = [r for r in reader if (r.get("portal_url") or "").strip()]

    with get_conn(db_path) as conn:
        active_urls: set[str] = set()
        for row in rows:
            portal_url = row["portal_url"].strip()
            parsed = urlparse(portal_url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                continue
            company_name = (row.get("company") or "").strip() or parsed.netloc
            connection_name = (row.get("connection_name") or "").strip()
            relation = (row.get("relation") or "").strip() or "Connection"
            notes = (row.get("notes") or "").strip()
            ats_type = detect_ats_type(portal_url)

            active_urls.add(portal_url)
            conn.execute(
                """
                INSERT INTO companies (name, portal_url, ats_type)
                VALUES (?, ?, ?)
                ON CONFLICT(portal_url) DO UPDATE SET
                    name = excluded.name,
                    ats_type = excluded.ats_type
                """,
                (company_name, portal_url, ats_type),
            )
            company_row = conn.execute(
                "SELECT id FROM companies WHERE portal_url = ?",
                (portal_url,),
            ).fetchone()
            company_id = company_row["id"]
            companies_synced += 1

            if connection_name:
                conn.execute(
                    """
                    INSERT INTO connections (name, relation, company_id, notes)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(name, company_id) DO UPDATE SET
                        relation = excluded.relation,
                        notes = excluded.notes
                    """,
                    (connection_name, relation, company_id, notes),
                )
                connections_synced += 1

    return {
        "companies_synced": companies_synced,
        "connections_synced": connections_synced,
    }
