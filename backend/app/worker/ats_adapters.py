from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse
import httpx


@dataclass
class RawJob:
    title: str
    job_url: str
    location: str = ""
    posted_at: str | None = None
    snippet: str = ""


def _extract_slug(portal_url: str) -> str:
    parts = [p for p in urlparse(portal_url).path.split("/") if p]
    return parts[0] if parts else ""


def _to_iso(ts: int | float | str | None) -> str | None:
    if ts is None or ts == "":
        return None
    if isinstance(ts, (int, float)):
        # Lever timestamps are milliseconds
        sec = ts / 1000.0 if ts > 1e12 else float(ts)
        return datetime.fromtimestamp(sec, tz=timezone.utc).isoformat()
    return str(ts)


async def fetch_greenhouse(portal_url: str, client: httpx.AsyncClient) -> list[RawJob]:
    slug = _extract_slug(portal_url)
    if not slug:
        return []
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    resp = await client.get(url, timeout=20.0)
    resp.raise_for_status()
    data = resp.json()
    jobs: list[RawJob] = []
    for item in data.get("jobs", []):
        loc = (item.get("location") or {}).get("name", "")
        content = (item.get("content") or "")[:600]
        jobs.append(
            RawJob(
                title=(item.get("title") or "").strip(),
                job_url=(item.get("absolute_url") or "").strip(),
                location=loc.strip(),
                posted_at=_to_iso(item.get("updated_at")),
                snippet=content,
            )
        )
    return [j for j in jobs if j.title and j.job_url]


async def fetch_lever(portal_url: str, client: httpx.AsyncClient) -> list[RawJob]:
    slug = _extract_slug(portal_url)
    if not slug:
        return []
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    resp = await client.get(url, timeout=20.0)
    resp.raise_for_status()
    data = resp.json()
    jobs: list[RawJob] = []
    for item in data if isinstance(data, list) else []:
        cats = item.get("categories") or {}
        loc = cats.get("location") or ""
        snippet = (item.get("descriptionPlain") or "")[:600]
        jobs.append(
            RawJob(
                title=(item.get("text") or "").strip(),
                job_url=(item.get("hostedUrl") or "").strip(),
                location=loc.strip(),
                posted_at=_to_iso(item.get("createdAt")),
                snippet=snippet,
            )
        )
    return [j for j in jobs if j.title and j.job_url]


async def fetch_ashby(portal_url: str, client: httpx.AsyncClient) -> list[RawJob]:
    slug = _extract_slug(portal_url)
    if not slug:
        return []
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
    resp = await client.get(url, timeout=20.0)
    resp.raise_for_status()
    data = resp.json()
    jobs: list[RawJob] = []
    for item in data.get("jobs", []):
        snippet = (item.get("descriptionPlain") or "")[:600]
        jobs.append(
            RawJob(
                title=(item.get("title") or "").strip(),
                job_url=(item.get("jobUrl") or "").strip(),
                location=(item.get("location") or "").strip(),
                posted_at=_to_iso(item.get("publishedAt")),
                snippet=snippet,
            )
        )
    return [j for j in jobs if j.title and j.job_url]


ATS_FETCHERS = {
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
}
