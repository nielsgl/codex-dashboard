from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CODEX_DASHBOARD_",
        env_file=BACKEND_ROOT / ".env",
        extra="ignore",
    )

    codex_home: Path = Path.home() / ".codex"
    app_data_dir: Path = Path.home() / ".codex-dashboard"
    duckdb_path: Path = Path.home() / ".codex-dashboard" / "analytics.duckdb"
    pricing_source_url: str = "https://openai.com/api/pricing/"
    unredacted_viewing_enabled: bool = False
    scheduler_enabled: bool = True
    scheduler_cron: str = "0 * * * *"  # hourly
    live_refresh_enabled: bool = True
    live_refresh_interval_seconds: int = 10
    live_refresh_startup_delay_seconds: int = 10
    api_host: str = "127.0.0.1"
    api_port: int = 18731


settings = Settings()
