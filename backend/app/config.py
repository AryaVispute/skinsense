"""Settings, read from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
# Committed copy of the runtime artifacts, refreshed by `python ml/build_all.py`.
DEFAULT_DATA_DIR = REPO_ROOT / "backend" / "artifacts"
DEV_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


def _split(value: str | None) -> list[str]:
    return [v.strip().rstrip("/") for v in (value or "").split(",") if v.strip()]


@dataclass(frozen=True)
class Settings:
    # Folder with the runtime artifacts listed in manifest.json.
    data_dir: Path = field(default_factory=lambda: Path(
        os.environ.get("SKINSENSE_DATA_DIR", DEFAULT_DATA_DIR)).resolve())
    # Production frontend URL(s), comma-separated, e.g. "https://skinsense.vercel.app".
    # FRONTEND_URL is the name used in render.yaml; SKINSENSE_FRONTEND_URL is still accepted.
    frontend_urls: list[str] = field(default_factory=lambda: _split(
        os.environ.get("FRONTEND_URL") or os.environ.get("SKINSENSE_FRONTEND_URL")))

    @property
    def cors_origins(self) -> list[str]:
        return DEV_ORIGINS + [u for u in self.frontend_urls if u not in DEV_ORIGINS]


def get_settings() -> Settings:
    return Settings()
