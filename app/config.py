"""Runtime settings, read from environment variables (and a local .env file if present)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")  # no-op when the file is absent (e.g. on Azure)

DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "returns_review.sqlite"
FIXTURE_PATH = PROJECT_ROOT / "data" / "fixture" / "demo_fixture.json"

# Olist timestamps are local Brazilian times; calendar days are counted in this zone.
BUSINESS_TZ = "America/Sao_Paulo"
DEFAULT_MODEL = "claude-haiku-5-5"


def db_path() -> Path:
    return Path(os.environ.get("SQLITE_DB_PATH") or DEFAULT_DB_PATH)


def anthropic_model() -> str:
    return os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL


def anthropic_key_available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))
