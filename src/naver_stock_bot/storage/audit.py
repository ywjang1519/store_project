from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from naver_stock_bot.exceptions import StorageError


def utc_now() -> datetime:
    return datetime.now(UTC)


def json_value(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(key): json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_value(item) for item in value]
    return value


class AuditLog:
    """Append-only JSON-lines log for administrator-visible state changes."""

    def __init__(
        self,
        data_dir: Path | str,
        *,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.path = Path(data_dir) / "audit.jsonl"
        self._clock = clock

    def record(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: str,
        before: Any,
        after: Any,
        user: str,
        at: datetime | None = None,
    ) -> dict[str, Any]:
        event = {
            "action": action,
            "after": json_value(after),
            "at": (at or self._clock()).isoformat(),
            "before": json_value(before),
            "entity_id": entity_id,
            "entity_type": entity_type,
            "user": user,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self.path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True))
                handle.write("\n")
        except OSError as exc:
            raise StorageError("Could not append the audit log") from exc
        return event

    def entries(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        events: list[dict[str, Any]] = []
        try:
            with self.path.open(encoding="utf-8") as handle:
                for line_number, line in enumerate(handle, start=1):
                    if not line.strip():
                        continue
                    value = json.loads(line)
                    if not isinstance(value, dict):
                        raise ValueError(f"line {line_number} is not an object")
                    events.append(value)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            raise StorageError("Could not read the audit log") from exc
        return events
