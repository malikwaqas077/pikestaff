"""Settings from environment variables (no secrets in the repo)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _data_dir() -> Path:
    env = os.environ.get("PIKE_DATA_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class Settings:
    db_url: str
    base_path: str
    static_dir: Path | None
    synthetic_count: int
    ai_per_hour: int
    ai_per_day: int
    demo: bool
    chat_per_hour: int = 60
    chat_per_day: int = 400

    @classmethod
    def from_env(cls) -> Settings:
        data = _data_dir()
        data.mkdir(parents=True, exist_ok=True)
        base = os.environ.get("PIKE_BASE_PATH", "").rstrip("/")
        if base and not base.startswith("/"):
            base = "/" + base
        static = os.environ.get("PIKE_STATIC_DIR")
        default_static = Path(__file__).resolve().parent / "static"
        static_dir = Path(static) if static else (default_static if default_static.exists() else None)
        return cls(
            db_url=os.environ.get("PIKE_DB_URL", f"sqlite:///{data / 'pikequote.db'}"),
            base_path=base,
            static_dir=static_dir,
            synthetic_count=int(os.environ.get("PIKE_SYNTHETIC_COUNT", "200")),
            ai_per_hour=int(os.environ.get("PIKE_AI_PER_HOUR", "10")),
            ai_per_day=int(os.environ.get("PIKE_AI_PER_DAY", "40")),
            chat_per_hour=int(os.environ.get("PIKE_CHAT_PER_HOUR", "60")),
            chat_per_day=int(os.environ.get("PIKE_CHAT_PER_DAY", "400")),
            demo=os.environ.get("PIKE_DEMO", "1") == "1",
        )
