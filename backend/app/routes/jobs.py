import json
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from app.csv_sync import sync_connections_csv
from app.db import get_conn
from app.gist_sync import backup_to_gist
from app.models import Bucket, ConnectionOut, JobOut, JobsResponse, JobStatusUpdate, UserStatus

router = APIRouter(prefix="/api", tags=["jobs"])


@router.get("/jobs", response_model=JobsResponse)
def list_jobs(
    bucket: Bucket | None = Query(default=None),
    role_tag: str | None = Query(default=None),
    company: str | None = Query(default=None),
    connection: str | None = Query(default=None),
    location: str | None = Query(default=None),
    user_status: UserStatus | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
):
    """List jobs sorted latest-first with optional filters and bucket counts."""
    with get_conn() as conn:
        # Bucket counts (respecting non-bucket filters so tabs stay accurate)
        base_where = ["j.is_active = 1"]
        params: list = []

        if company:
            base_where.append("LOWER(c.name) LIKE ?")
            params.append(f"%{company.strip().lower()}%")
        if location:
            base_where.append("LOWER(j.location) LIKE ?")
            params.append(f"%{location.strip().lower()}%")
        if user_status:
            base_where.append("j.user_status = ?")
            params.append(user_status)
        if role_tag:
            base_where.append("j.role_tags LIKE ?")
            params.append(f'%"{role_tag.strip()}"%')
        if q:
            base_where.append("(LOWER(j.title) LIKE ? OR LOWER(c.name) LIKE ? OR LOWER(j.classification_reason) LIKE ?)")
            term = f"%{q.strip().lower()}%"
            params.extend([term, term, term])
        if connection:
            base_where.append(
                "EXISTS (SELECT 1 FROM connections cn WHERE cn.company_id = c.id AND LOWER(cn.name) LIKE ?)"
            )
            params.append(f"%{connection.strip().lower()}%")

        where_sql = " AND ".join(base_where)

        count_rows = conn.execute(
            f"""
            SELECT j.bucket, COUNT(*) AS cnt
            FROM jobs j
            JOIN companies c ON c.id = j.company_id
            WHERE {where_sql}
            GROUP BY j.bucket
            """,
            params,
        ).fetchall()

        counts: dict[Bucket, int] = {
            "relevant": 0,
            "on_the_border": 0,
            "out_of_range": 0,
        }
        for row in count_rows:
            counts[row["bucket"]] = row["cnt"]

        item_where = list(base_where)
        item_params = list(params)
        if bucket:
            item_where.append("j.bucket = ?")
            item_params.append(bucket)

        rows = conn.execute(
            f"""
            SELECT j.*, c.name AS company_name
            FROM jobs j
            JOIN companies c ON c.id = j.company_id
            WHERE {' AND '.join(item_where)}
            ORDER BY COALESCE(j.posted_at, j.first_seen_at) DESC, j.id DESC
            LIMIT ?
            """,
            (*item_params, limit),
        ).fetchall()

        conn_rows = conn.execute(
            "SELECT company_id, name, relation, notes FROM connections"
        ).fetchall()
        conns_by_company: dict[int, list[dict[str, str]]] = {}
        for cr in conn_rows:
            conns_by_company.setdefault(cr["company_id"], []).append(
                {
                    "name": cr["name"],
                    "relation": cr["relation"],
                    "notes": cr["notes"],
                }
            )

        items = [
            JobOut(
                id=r["id"],
                company_id=r["company_id"],
                company_name=r["company_name"],
                title=r["title"],
                job_url=r["job_url"],
                location=r["location"],
                role_tags=json.loads(r["role_tags"] or "[]"),
                bucket=r["bucket"],
                classification_reason=r["classification_reason"],
                posted_at=r["posted_at"],
                first_seen_at=r["first_seen_at"],
                user_status=r["user_status"],
                connections=conns_by_company.get(r["company_id"], []),
            )
            for r in rows
        ]

        return JobsResponse(
            items=items,
            total=sum(counts.values()),
            counts=counts,
        )


@router.patch("/jobs/{job_id}", response_model=JobOut)
def update_job_status(job_id: int, payload: JobStatusUpdate, background_tasks: BackgroundTasks):
    """Update tracking status for a job (new, saved, asked_referral, applied, ignored)."""
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE jobs SET user_status = ? WHERE id = ?",
            (payload.user_status, job_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Job not found")

        row = conn.execute(
            """
            SELECT j.*, c.name AS company_name
            FROM jobs j
            JOIN companies c ON c.id = j.company_id
            WHERE j.id = ?
            """,
            (job_id,),
        ).fetchone()
        conn_rows = conn.execute(
            "SELECT name, relation, notes FROM connections WHERE company_id = ?",
            (row["company_id"],),
        ).fetchall()

        result = JobOut(
            id=row["id"],
            company_id=row["company_id"],
            company_name=row["company_name"],
            title=row["title"],
            job_url=row["job_url"],
            location=row["location"],
            role_tags=json.loads(row["role_tags"] or "[]"),
            bucket=row["bucket"],
            classification_reason=row["classification_reason"],
            posted_at=row["posted_at"],
            first_seen_at=row["first_seen_at"],
            user_status=row["user_status"],
            connections=[
                {"name": c["name"], "relation": c["relation"], "notes": c["notes"]}
                for c in conn_rows
            ],
        )

    background_tasks.add_task(backup_to_gist)
    return result


@router.get("/connections", response_model=list[ConnectionOut])
def list_connections():
    """List all connections and their company portal scrape status."""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT cn.id, cn.name, cn.relation, cn.notes,
                   c.id AS company_id, c.name AS company_name,
                   c.portal_url, c.ats_type, c.last_scraped_at,
                   c.last_status, c.last_error
            FROM connections cn
            JOIN companies c ON c.id = cn.company_id
            ORDER BY c.name ASC, cn.name ASC
            """
        ).fetchall()
        return [ConnectionOut(**dict(r)) for r in rows]


@router.post("/connections/sync")
def trigger_csv_sync():
    """Re-read connections.csv and sync companies/connections into SQLite."""
    return sync_connections_csv()
