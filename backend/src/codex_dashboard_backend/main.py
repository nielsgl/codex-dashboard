from __future__ import annotations

from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import router
from .config import settings
from .db import ensure_db
from .services.live_refresh import LiveRefreshCoordinator, RefreshEventBroadcaster
from .services.pipeline import pipeline_service


scheduler: BackgroundScheduler | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global scheduler
    ensure_db()

    app.state.live_refresh = LiveRefreshCoordinator(
        pipeline_service,
        RefreshEventBroadcaster(),
        enabled=settings.live_refresh_enabled,
        interval_seconds=settings.live_refresh_interval_seconds,
        startup_delay_seconds=settings.live_refresh_startup_delay_seconds,
    )
    live_refresh: LiveRefreshCoordinator = app.state.live_refresh
    await live_refresh.start()

    if settings.scheduler_enabled:
        scheduler = BackgroundScheduler(timezone="Europe/Amsterdam")
        scheduler.add_job(pipeline_service.run_refresh, CronTrigger.from_crontab(settings.scheduler_cron), id="hourly-refresh", replace_existing=True)
        scheduler.start()

    yield

    await live_refresh.stop()

    if scheduler is not None:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Codex Dashboard API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


def main() -> None:
    import uvicorn

    uvicorn.run(
        "codex_dashboard_backend.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True,
    )
