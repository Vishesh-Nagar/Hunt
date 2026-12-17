import asyncio
import re
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup

from app.worker.ats_adapters import RawJob


JOB_URL_HINT = re.compile(
    r"(job|jobs|career|careers|opening|openings|position|role|apply|posting|requisition)",
    re.IGNORECASE,
)
SKIP_TEXT = re.compile(
    r"^(apply|apply now|learn more|view all|see all|back|home|login|sign in|privacy|terms|cookie|jobs|careers|openings|open positions)$",
    re.IGNORECASE,
)


def parse_jobs_from_html(html: str, base_url: str) -> list[RawJob]:
    """Extract likely job links from rendered HTML."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(["nav", "header", "footer"]):
        tag.decompose()
    seen: set[str] = set()
    jobs: list[RawJob] = []

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith("#") or href.startswith("mailto:") or href.startswith("javascript:"):
            continue
        abs_url = urljoin(base_url, href)
        if abs_url in seen or abs_url.rstrip("/") == base_url.rstrip("/"):
            continue

        title = " ".join(a.get_text(" ", strip=True).split())
        if len(title) < 4 or len(title) > 140 or SKIP_TEXT.match(title):
            continue

        parsed_path = urlparse(abs_url).path
        if not (JOB_URL_HINT.search(parsed_path) or any(k in title.lower() for k in ("engineer", "developer", "sde", "intern", "architect", "scientist", "analyst"))):
            continue

        seen.add(abs_url)
        parent_text = " ".join(a.parent.get_text(" ", strip=True).split())[:300] if a.parent else ""
        jobs.append(
            RawJob(
                title=title,
                job_url=abs_url,
                location="",
                posted_at=None,
                snippet=parent_text,
            )
        )

    return jobs


def _scrape_with_playwright_sync(portal_url: str, user_agent: str) -> list[RawJob]:
    """Run Playwright synchronously in a worker thread (avoids Windows SelectorEventLoop subprocess NotImplementedError)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(user_agent=user_agent)
            page.goto(portal_url, wait_until="domcontentloaded", timeout=60000)
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                # Analytics/polling scripts often prevent networkidle; allow SPA render time
                page.wait_for_timeout(3000)
            html = page.content()
            return parse_jobs_from_html(html, page.url)
        finally:
            browser.close()


async def scrape_generic_portal(portal_url: str) -> list[RawJob]:
    """Fetch portal via httpx first, falling back to Playwright for JS-rendered pages."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    try:
        async with httpx.AsyncClient(follow_redirects=True, headers=headers) as client:
            resp = await client.get(portal_url, timeout=20.0)
            if resp.status_code == 200:
                jobs = parse_jobs_from_html(resp.text, str(resp.url))
                if jobs:
                    return jobs
    except Exception:
        pass

    # Fallback to headless Chromium via Playwright in a thread for SPA / JS-rendered career boards
    return await asyncio.to_thread(_scrape_with_playwright_sync, portal_url, headers["User-Agent"])
