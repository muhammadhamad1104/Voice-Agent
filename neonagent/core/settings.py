"""Centralised configuration loaded from env vars / .env file."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings

# Load .env from repo root (two levels up from this file)
_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(_ENV_PATH, override=False)


class Settings(BaseSettings):
    """Application-wide settings.  All values come from env vars."""

    # ── LLM ──────────────────────────────────────
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    gemini_model: str = Field(default="gemini-2.0-flash", alias="GEMINI_MODEL")
    groq_model: str = Field(default="llama-3.3-70b-versatile", alias="GROQ_MODEL")

    # ── Audio / STT / TTS ────────────────────────
    whisper_model: str = Field(default="base", alias="WHISPER_MODEL")
    tts_engine: Literal["pyttsx3", "edge-tts"] = Field(default="pyttsx3", alias="TTS_ENGINE")

    # ── Server ───────────────────────────────────
    host: str = Field(default="127.0.0.1", alias="HOST")
    port: int = Field(default=9300, alias="PORT")

    # ── Safety ───────────────────────────────────
    max_shell_cmd_len: int = Field(default=500, alias="MAX_SHELL_CMD_LEN")
    dry_run: bool = Field(default=False, alias="DRY_RUN")

    # ── Logging ──────────────────────────────────
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_format: Literal["json", "console"] = Field(default="json", alias="LOG_FORMAT")
    audit_db_path: str = Field(default="audit.db", alias="AUDIT_DB_PATH")

    model_config = {"env_prefix": "", "populate_by_name": True}


# Singleton – import `settings` anywhere.
settings = Settings()
