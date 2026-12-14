from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "xhs-pla"
    api_prefix: str = "/api"

    database_url: str = "sqlite:///./data/xhs_pla.db"

    # LLM: http = OpenAI-compatible chat completions; mock = offline deterministic
    llm_backend: str = "mock"
    llm_base_url: str = "https://api.minimax.chat/v1"
    llm_api_key: str = ""
    llm_model: str = "MiniMax-M2"
    llm_timeout: int = 120

    # Media generation via the mcode-tools Matrix connector
    matrix_cli: str = "mcode-tools"
    matrix_timeout: int = 600

    video_model: str = "MiniMax-H3"
    video_resolution: str = "768P"
    video_ratio: str = "9:16"

    # Hotspots older than this are dropped: a Xiaohongshu post about a
    # three-week-old launch has no traffic left to win.
    hotspot_max_age_days: int = 14
    hotspot_max_items_per_source: int = 120

    work_dir: str = "./data"
    media_dir: str = "./media"
    export_dir: str = "./exports"

    def work_path(self) -> Path:
        return Path(self.work_dir).resolve()

    def media_path(self) -> Path:
        return Path(self.media_dir).resolve()

    def export_path(self) -> Path:
        return Path(self.export_dir).resolve()

    def ensure_dirs(self) -> None:
        for p in (self.work_path(), self.media_path(), self.export_path()):
            p.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()