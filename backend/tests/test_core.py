import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.classifier.rules import classify_with_rules
from app.config import settings
from app.csv_sync import detect_ats_type, sync_connections_csv
from app.db import get_conn, init_db
from app.gist_sync import export_snapshot, import_snapshot
from app.main import app
from app.worker.html_scraper import parse_jobs_from_html


def test_detect_ats_type():
    assert detect_ats_type("https://boards.greenhouse.io/stripe") == "greenhouse"
    assert detect_ats_type("https://jobs.lever.co/netflix") == "lever"
    assert detect_ats_type("https://jobs.ashbyhq.com/linear") == "ashby"
    assert detect_ats_type("https://careers.example.com/jobs") == "generic"


def test_rules_classifier_buckets():
    r1 = classify_with_rules("Software Development Engineer I (Java Backend)", "0-2 years experience")
    assert r1.bucket == "relevant"
    assert "SDE" in r1.role_tags
    assert "Java Backend" in r1.role_tags

    r2 = classify_with_rules("Senior Staff Software Engineer", "8+ years experience")
    assert r2.bucket == "out_of_range"

    r3 = classify_with_rules("Enterprise Account Executive")
    assert r3.bucket == "out_of_range"

    r4 = classify_with_rules("Software Engineer - Backend")
    assert r4.bucket == "on_the_border"
    assert r4.needs_llm is True


def test_parse_jobs_from_html():
    html = """
    <html><body>
      <nav><a href="/about">About</a><a href="/jobs">Jobs</a></nav>
      <div class="opening">
        <a href="/careers/jobs/12345">Junior Backend Engineer</a>
        <span>Bengaluru, India</span>
      </div>
      <div class="opening">
        <a href="https://example.com/apply/99">Apply Now</a>
      </div>
    </body></html>
    """
    jobs = parse_jobs_from_html(html, "https://example.com/careers")
    assert len(jobs) == 1
    assert jobs[0].title == "Junior Backend Engineer"
    assert jobs[0].job_url == "https://example.com/careers/jobs/12345"


def test_csv_sync_and_jobs_api(tmp_path: Path, monkeypatch):
    csv_file = tmp_path / "connections.csv"
    csv_file.write_text(
        "connection_name,relation,company,portal_url,notes\n"
        "Rahul,Friend,Acme,https://boards.greenhouse.io/acme,Backend\n"
        "Evil,Attacker,Local,file:///app/data/connections.csv,SSRF attempt\n",
        encoding="utf-8",
    )
    db_file = tmp_path / "test.db"

    monkeypatch.setattr(settings, "connections_csv_path", str(csv_file))
    monkeypatch.setattr(settings, "sqlite_db_path", str(db_file))

    init_db(str(db_file))
    res = sync_connections_csv(str(csv_file), str(db_file))
    assert res["companies_synced"] == 1
    assert res["connections_synced"] == 1

    with get_conn(str(db_file)) as conn:
        comp_id = conn.execute("SELECT id FROM companies").fetchone()["id"]
        conn.execute(
            """
            INSERT INTO jobs (company_id, title, job_url, location, role_tags, bucket, classification_reason, posted_at, first_seen_at)
            VALUES
              (?, 'Older SDE I', 'https://acme.com/1', 'Remote', '["SDE"]', 'relevant', 'Good fit', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z'),
              (?, 'Newer AI Engineer (Junior)', 'https://acme.com/2', 'Bengaluru', '["AI Eng"]', 'relevant', 'Great fit', '2026-12-15T00:00:00Z', '2026-12-15T00:00:00Z'),
              (?, 'Staff Architect', 'https://acme.com/3', 'Remote', '["Backend"]', 'out_of_range', 'Too senior', '2026-12-16T00:00:00Z', '2026-12-16T00:00:00Z')
            """,
            (comp_id, comp_id, comp_id),
        )

    with TestClient(app) as client:
        resp = client.get("/api/jobs?bucket=relevant")
        assert resp.status_code == 200
        data = resp.json()
        assert data["counts"] == {"relevant": 2, "on_the_border": 0, "out_of_range": 1}
        assert len(data["items"]) == 2
        # Latest job first
        assert data["items"][0]["title"] == "Newer AI Engineer (Junior)"
        assert data["items"][0]["connections"][0]["name"] == "Rahul"

        patch = client.patch(f"/api/jobs/{data['items'][0]['id']}", json={"user_status": "asked_referral"})
        assert patch.status_code == 200
        assert patch.json()["user_status"] == "asked_referral"


def test_gist_snapshot_roundtrip(tmp_path: Path):
    csv_file = tmp_path / "connections.csv"
    csv_file.write_text(
        "connection_name,relation,company,portal_url,notes\n"
        "Rahul,Friend,Acme,https://boards.greenhouse.io/acme,Private note\n",
        encoding="utf-8",
    )
    db1 = str(tmp_path / "db1.db")
    db2 = str(tmp_path / "db2.db")

    init_db(db1)
    sync_connections_csv(str(csv_file), db1)
    with get_conn(db1) as conn:
        comp_id = conn.execute("SELECT id FROM companies").fetchone()["id"]
        conn.execute(
            """
            INSERT INTO jobs (company_id, title, job_url, location, role_tags, bucket, classification_reason, first_seen_at, user_status)
            VALUES (?, 'SDE I', 'https://acme.com/99', 'Remote', '["SDE"]', 'relevant', 'Good fit', '2026-12-18T00:00:00Z', 'applied')
            """,
            (comp_id,),
        )

    snapshot = export_snapshot(db1)
    assert "connections" not in snapshot
    assert len(snapshot["jobs"]) == 1
    assert snapshot["jobs"][0]["user_status"] == "applied"

    init_db(db2)
    sync_connections_csv(str(csv_file), db2)
    restored = import_snapshot(snapshot, db2)
    assert restored == 1
    with get_conn(db2) as conn:
        row = conn.execute("SELECT title, user_status FROM jobs").fetchone()
        assert row["title"] == "SDE I"
        assert row["user_status"] == "applied"

