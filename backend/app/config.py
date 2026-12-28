"""Environment-backed configuration settings (no hardcoded secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _parse_origins(raw: str) -> list[str]:
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    env: str = field(default_factory=lambda: os.getenv("KARDASHEV_ENV", "development"))
    db_path: Path = field(
        default_factory=lambda: Path(os.getenv("KARDASHEV_DB_PATH", "data/kardashev.db"))
    )
    cors_origins: list[str] = field(
        default_factory=lambda: _parse_origins(
            os.getenv(
                "KARDASHEV_CORS_ORIGINS",
                "http://127.0.0.1:5173,http://localhost:5173",
            )
        )
    )
    default_ai_provider: str = field(
        default_factory=lambda: os.getenv("KARDASHEV_DEFAULT_AI_PROVIDER", "rule_based")
    )


def get_settings() -> Settings:
    return Settings()
