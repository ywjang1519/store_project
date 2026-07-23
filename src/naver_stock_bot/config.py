from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from naver_stock_bot.exceptions import ConfigurationError


@dataclass(frozen=True)
class AppConfig:
    naver_client_id: str = field(repr=False)
    naver_client_secret: str = field(repr=False)
    slack_bot_token: str = field(repr=False)
    slack_app_token: str = field(repr=False)
    slack_channel_id: str
    stock_data_dir: Path
    initial_admin_ids: frozenset[str]
    naver_proxy_url: str | None = field(default=None, repr=False)
    timezone: str = "Asia/Seoul"
    retry_attempts: int = 3
    retry_base_seconds: float = 1.0
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> AppConfig:
        if env_file is not None:
            load_dotenv(env_file, override=True)
        else:
            load_dotenv()

        required = {
            "NAVER_CLIENT_ID": os.getenv("NAVER_CLIENT_ID", "").strip(),
            "NAVER_CLIENT_SECRET": os.getenv("NAVER_CLIENT_SECRET", "").strip(),
            "SLACK_BOT_TOKEN": os.getenv("SLACK_BOT_TOKEN", "").strip(),
            "SLACK_APP_TOKEN": os.getenv("SLACK_APP_TOKEN", "").strip(),
            "SLACK_CHANNEL_ID": os.getenv("SLACK_CHANNEL_ID", "").strip(),
            "STOCK_DATA_DIR": os.getenv("STOCK_DATA_DIR", "").strip(),
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise ConfigurationError(f"Missing required settings: {', '.join(missing)}")

        attempts = _positive_int("API_RETRY_ATTEMPTS", default=3)
        base_seconds = _positive_float("API_RETRY_BASE_SECONDS", default=1.0)
        admins = frozenset(
            item.strip() for item in os.getenv("INITIAL_ADMIN_IDS", "").split(",") if item.strip()
        )
        if not admins:
            raise ConfigurationError("INITIAL_ADMIN_IDS must contain at least one Slack user ID")

        return cls(
            naver_client_id=required["NAVER_CLIENT_ID"],
            naver_client_secret=required["NAVER_CLIENT_SECRET"],
            slack_bot_token=required["SLACK_BOT_TOKEN"],
            slack_app_token=required["SLACK_APP_TOKEN"],
            slack_channel_id=required["SLACK_CHANNEL_ID"],
            stock_data_dir=Path(required["STOCK_DATA_DIR"]).expanduser(),
            initial_admin_ids=admins,
            naver_proxy_url=os.getenv("NAVER_PROXY_URL", "").strip() or None,
            timezone=os.getenv("STOCK_TIMEZONE", "Asia/Seoul").strip() or "Asia/Seoul",
            retry_attempts=attempts,
            retry_base_seconds=base_seconds,
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
        )


def _positive_int(name: str, default: int) -> int:
    raw = os.getenv(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer") from exc
    if value < 1:
        raise ConfigurationError(f"{name} must be at least 1")
    return value


def _positive_float(name: str, default: float) -> float:
    raw = os.getenv(name, str(default))
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be a number") from exc
    if value <= 0:
        raise ConfigurationError(f"{name} must be greater than 0")
    return value
