from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CODEX_DASHBOARD_", env_file=".env", extra="ignore")

    codex_home: Path = Path.home() / ".codex"
    app_data_dir: Path = Path.home() / ".codex-dashboard"
    duckdb_path: Path = Path.home() / ".codex-dashboard" / "analytics.duckdb"
    pricing_source_url: str = "https://openai.com/api/pricing/"
    scheduler_enabled: bool = True
    scheduler_cron: str = "0 * * * *"  # hourly


settings = Settings()
