from typing import Literal
from pydantic import BaseModel, Field


Bucket = Literal["relevant", "on_the_border", "out_of_range"]
UserStatus = Literal["new", "saved", "asked_referral", "applied", "ignored"]


class ConnectionOut(BaseModel):
    id: int
    name: str
    relation: str
    company_id: int
    company_name: str
    portal_url: str
    ats_type: str
    notes: str = ""
    last_scraped_at: str | None = None
    last_status: str = "pending"
    last_error: str | None = None


class JobOut(BaseModel):
    id: int
    company_id: int
    company_name: str
    title: str
    job_url: str
    location: str
    role_tags: list[str]
    bucket: Bucket
    classification_reason: str
    posted_at: str | None = None
    first_seen_at: str
    user_status: UserStatus
    connections: list[dict[str, str]] = Field(default_factory=list)


class JobsResponse(BaseModel):
    items: list[JobOut]
    total: int
    counts: dict[Bucket, int]


class JobStatusUpdate(BaseModel):
    user_status: UserStatus


class ScrapeStatusOut(BaseModel):
    is_running: bool
    last_run: dict | None = None
    companies_count: int
    connections_count: int
