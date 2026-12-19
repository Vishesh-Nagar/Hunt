from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.csv_sync import sync_connections_csv
from app.db import init_db
from app.gist_sync import restore_from_gist_if_empty
from app.routes.jobs import router as jobs_router
from app.routes.scrape import router as scrape_router
from app.worker.scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    sync_connections_csv()
    restore_from_gist_if_empty()
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


is_prod = settings.env.lower() == "production"

app = FastAPI(
    title="Referral Job Hunter API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if is_prod else "/docs",
    redoc_url=None if is_prod else "/redoc",
    openapi_url=None if is_prod else "/openapi.json",
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(jobs_router)
app.include_router(scrape_router)


@app.get("/health")
def health():
    return {"status": "ok"}
