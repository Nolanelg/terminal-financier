"""Runtime configuration, read from environment variables / .env.

No secret is ever hard-coded. Every API key is optional: when it is missing, the
corresponding provider either works in keyless mode or reports itself as
"not configured" in /api/sources.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT / ".env"), ".env"), env_prefix="TF_", extra="ignore", env_ignore_empty=True
    )

    host: str = "127.0.0.1"
    port: int = 8000
    data_dir: Path = ROOT / "data"
    # Allowed browser origins for the dev frontend.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    http_timeout: float = 20.0
    # Seconds between two evaluations of the alert engine.
    alert_interval: int = 60
    alerts_enabled: bool = True
    # Optional key: FRED works without it (keyless CSV); a key adds series metadata.
    fred_api_key: str | None = None
    # SEC requires a descriptive User-Agent with YOUR contact e-mail
    # (e.g. "TerminalFinancier/1.0 jane@example.org"). Set it in .env.
    sec_user_agent: str = ""
    offline: bool = False  # when true, providers never hit the network (tests / demo)

    @field_validator("sec_user_agent")
    @classmethod
    def _sec_ua(cls, v: str) -> str:
        """Treat empty values and documentation placeholders as "not set"."""
        v = (v or "").strip()
        if not v or "you@example.com" in v or "@" not in v:
            return ""
        return v

    @property
    def sec_contact_set(self) -> bool:
        return bool(self.sec_user_agent)

    @property
    def db_path(self) -> Path:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return self.data_dir / "terminal.db"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
