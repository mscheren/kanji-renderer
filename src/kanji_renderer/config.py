"""Settings from the environment (.env), validated once at startup."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
REASONING_EFFORTS = ("low", "medium", "high")
DEFAULT_JOTOBA_URL = "https://jotoba.de"


class ConfigError(RuntimeError):
    """Raised when required settings are missing or invalid."""


@dataclass(frozen=True)
class Settings:
    """All runtime settings. Created by `load_settings()` or directly in tests."""

    gemini_api_key: str
    gemini_base_url: str = DEFAULT_BASE_URL
    model_analysis: str = DEFAULT_MODEL
    model_chat: str = DEFAULT_MODEL
    reasoning_effort_analysis: str | None = "low"
    reasoning_effort_chat: str | None = "low"
    db_path: Path = PROJECT_ROOT / "data" / "app.db"
    max_upload_mb: int = 10
    chat_history_limit: int = 20
    jotoba_base_url: str = DEFAULT_JOTOBA_URL
    dictionary_timeout_seconds: int = 10
    dictionary_max_kanji: int = 100  # per render; Kanji beyond this keep the model's data (Jotoba fair use)

    @property
    def max_upload_bytes(self) -> int:
        """Maximum size of a single uploaded image in bytes."""
        return self.max_upload_mb * 1024 * 1024


def _path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def _effort(name: str, default: str) -> str | None:
    value = os.environ.get(name, default).strip()
    if value and value not in REASONING_EFFORTS:
        raise ConfigError(f"{name} must be empty or one of {REASONING_EFFORTS}, got '{value}'")
    return value or None


def _url(name: str, default: str) -> str:
    value = os.environ.get(name, default).strip().rstrip("/")
    if not value.startswith(("https://", "http://")):
        raise ConfigError(f"{name} must be an http(s) URL, got '{value}'")
    return value


def _positive_int(name: str, default: str) -> int:
    raw = os.environ.get(name, default).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got '{raw}'") from exc
    if value <= 0:
        raise ConfigError(f"{name} must be positive, got {value}")
    return value


def load_settings(env_file: Path | None = None) -> Settings:
    """Load settings from the environment and the .env file.

    Args:
        env_file: Optional path to a .env file; defaults to `<project root>/.env`.

    Raises:
        ConfigError: If GEMINI_API_KEY is missing or a value is invalid. The message names the value.
    """
    load_dotenv(env_file or PROJECT_ROOT / ".env")
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ConfigError("GEMINI_API_KEY is not set (see .env.example)")
    env = os.environ.get
    return Settings(
        gemini_api_key=api_key,
        gemini_base_url=env("GEMINI_BASE_URL", DEFAULT_BASE_URL).strip(),
        model_analysis=env("GEMINI_MODEL_ANALYSIS", DEFAULT_MODEL).strip(),
        model_chat=env("GEMINI_MODEL_CHAT", DEFAULT_MODEL).strip(),
        reasoning_effort_analysis=_effort("REASONING_EFFORT_ANALYSIS", "low"),
        reasoning_effort_chat=_effort("REASONING_EFFORT_CHAT", "low"),
        db_path=_path(env("DB_PATH", "data/app.db")),
        max_upload_mb=_positive_int("MAX_UPLOAD_MB", "10"),
        chat_history_limit=_positive_int("CHAT_HISTORY_LIMIT", "20"),
        jotoba_base_url=_url("JOTOBA_BASE_URL", DEFAULT_JOTOBA_URL),
        dictionary_timeout_seconds=_positive_int("DICTIONARY_TIMEOUT_SECONDS", "10"),
        dictionary_max_kanji=_positive_int("DICTIONARY_MAX_KANJI", "100"),
    )
