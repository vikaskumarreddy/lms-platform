import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import (
    accounts,
    analytics,
    auth,
    budget,
    categories,
    characters,
    dashboard,
    editor,
    filmmaker,
    media,
    publishing,
    research,
    scripts,
    settings as settings_api,
    videos,
    voices,
    workflows,
)
from app.core.config import settings
from app.core.database import engine
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimitMiddleware
from app.core.redis_client import check_redis_health
from app.services.scheduler import start_scheduler, stop_scheduler

configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("Axisora Forge Media Engine API starting (env=%s)", settings.APP_ENV)
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()
        logger.info("Axisora Forge Media Engine API shutting down")


app = FastAPI(
    title="Axisora Forge — Autonomous AI Media Engine API",
    description="Learn. Build. Laugh. Grow. End-to-end research, scripting, voice, FFmpeg rendering, QA, publishing & analytics API.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware)


@app.get("/api/health", tags=["health"])
def health_check():
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_ok = True
    except Exception as exc:
        logger.warning("DB health check failed: %s", exc)
    redis_ok = check_redis_health()
    return {
        "status": "ok" if (db_ok and redis_ok) else "degraded",
        "brand": "Axisora Forge",
        "tagline": "Learn. Build. Laugh. Grow.",
        "database": "up" if db_ok else "down",
        "redis": "up" if redis_ok else "down",
    }


app.include_router(auth.router)
app.include_router(accounts.router)
app.include_router(dashboard.router)
app.include_router(editor.router)
app.include_router(categories.router)
app.include_router(research.router)
app.include_router(scripts.router)
app.include_router(characters.router)
app.include_router(filmmaker.router)
app.include_router(voices.router)
app.include_router(videos.router)
app.include_router(publishing.router)
app.include_router(analytics.router)
app.include_router(budget.router)
app.include_router(workflows.router)
app.include_router(settings_api.router)
app.include_router(media.router)
