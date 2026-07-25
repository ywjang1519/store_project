from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"(?i)(authorization)"
            r"(\s*[\"']?\s*[:=]\s*[\"']?\s*)"
            r"(?:(?:bearer|basic)\s+)?"
            r"([^\s,;\"'}\]]+)"
        ),
        r"\1\2[REDACTED]",
    ),
    (
        re.compile(
            r"(?i)((?:client[_ -]?secret(?:[_ -]?sign)?|access[_ -]?token|app[_ -]?token))"
            r"(\s*[\"']?\s*[:=]\s*[\"']?\s*)"
            r"([^\s,;\"'}\]]+)"
        ),
        r"\1\2[REDACTED]",
    ),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]+", re.IGNORECASE), "[REDACTED]"),
    (re.compile(r"\bxapp-[A-Za-z0-9-]+", re.IGNORECASE), "[REDACTED]"),
    (
        re.compile(r"\bBearer\s+[\w.~+/=-]+", re.IGNORECASE),
        "[REDACTED]",
    ),
)


def redact_secrets(value: str) -> str:
    """Remove supported credential forms from user-visible or logged text."""

    redacted = value
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


class SecretRedactionFilter(logging.Filter):
    """Redact credentials from the main log message before handler processing."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact_secrets(record.getMessage())
        record.args = ()
        return True


class SecretRedactingFormatter(logging.Formatter):
    """Redact the complete rendered record, including exception tracebacks."""

    def format(self, record: logging.LogRecord) -> str:
        return redact_secrets(super().format(record))


def configure_logging(data_dir: Path, level: str = "INFO") -> Path:
    """Configure console and rotating-file logs and return the log file path."""

    log_dir = data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "naver-stock-bot.log"

    formatter = SecretRedactingFormatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    redactor = SecretRedactionFilter()
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    handlers.append(
        RotatingFileHandler(
            log_file,
            maxBytes=2 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
    )
    for handler in handlers:
        handler.setFormatter(formatter)
        handler.addFilter(redactor)

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    for handler in handlers:
        root.addHandler(handler)
    return log_file
