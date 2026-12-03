"""Runtime configuration loaded from environment variables and local .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = Path(__file__).resolve().parent / "static"

# Load local .env if present; existing process environment variables take precedence.
load_dotenv(BASE_DIR / ".env", override=False)


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    gemini_fallback_models: tuple[str, ...]
    gemini_timeout_seconds: float
    cv_path: Path
    max_body_bytes: int
    max_message_chars: int
    max_history_turns: int
    rate_limit_requests: int
    rate_limit_window_seconds: int
    faq_cache_ttl_seconds: int
    faq_cache_max_entries: int


def load_settings() -> Settings:
    primary_model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash"
    raw_fallbacks = os.getenv(
        "GEMINI_FALLBACK_MODELS",
        "gemini-3.5-flash-lite,gemini-flash-lite-latest,gemini-3-flash-preview",
    )
    fallback_models = tuple(
        m.strip() for m in raw_fallbacks.split(",") if m.strip() and m.strip() != primary_model
    )
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=primary_model,
        gemini_fallback_models=fallback_models,
        gemini_timeout_seconds=_float_env("GEMINI_TIMEOUT_SECONDS", 25.0),
        cv_path=Path(os.getenv("CV_DATA_PATH", str(DATA_DIR / "cv.json"))),
        max_body_bytes=_int_env("MAX_BODY_BYTES", 16 * 1024),
        max_message_chars=_int_env("MAX_MESSAGE_CHARS", 1000),
        max_history_turns=_int_env("MAX_HISTORY_TURNS", 10),
        rate_limit_requests=_int_env("RATE_LIMIT_REQUESTS", 20),
        rate_limit_window_seconds=_int_env("RATE_LIMIT_WINDOW_SECONDS", 60),
        faq_cache_ttl_seconds=_int_env("FAQ_CACHE_TTL_SECONDS", 300),
        faq_cache_max_entries=_int_env("FAQ_CACHE_MAX_ENTRIES", 128),
    )
