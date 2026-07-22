from __future__ import annotations

import json
import os
import shutil
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from naver_stock_bot.exceptions import StorageError

ReplaceFunction = Callable[[str | os.PathLike[str], str | os.PathLike[str]], None]


class AtomicFiles:
    """Write local state with same-directory replacement and lock retries."""

    def __init__(
        self,
        *,
        replace: ReplaceFunction = os.replace,
        sleep: Callable[[float], None] = time.sleep,
        attempts: int = 5,
        retry_delay: float = 0.05,
    ) -> None:
        if attempts < 1:
            raise ValueError("attempts must be at least one")
        self._replace = replace
        self._sleep = sleep
        self._attempts = attempts
        self._retry_delay = retry_delay

    def replace_with(self, destination: Path, write_temporary: Callable[[Path], None]) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.{os.getpid()}.tmp")
        try:
            write_temporary(temporary)
            for attempt in range(self._attempts):
                try:
                    self._replace(temporary, destination)
                    return
                except PermissionError as exc:
                    if attempt + 1 == self._attempts:
                        raise StorageError(
                            f"Could not replace {destination.name}; close Excel and try again"
                        ) from exc
                    self._sleep(self._retry_delay * (attempt + 1))
                except OSError as exc:
                    raise StorageError(f"Could not replace {destination.name}") from exc
        finally:
            temporary.unlink(missing_ok=True)

    def write_json(self, destination: Path, value: Any) -> None:
        def write(path: Path) -> None:
            with path.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")

        self.replace_with(destination, write)


def backup_file(path: Path, backup_dir: Path, at: datetime) -> Path | None:
    """Copy an existing file to a deterministic, collision-safe backup name."""
    if not path.exists():
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = at.strftime("%Y%m%dT%H%M%S%f")
    candidate = backup_dir / f"{path.stem}-{stamp}{path.suffix}"
    counter = 1
    while candidate.exists():
        candidate = backup_dir / f"{path.stem}-{stamp}-{counter}{path.suffix}"
        counter += 1
    try:
        shutil.copy2(path, candidate)
    except OSError as exc:
        raise StorageError(f"Could not back up {path.name}") from exc
    return candidate


def read_json(path: Path, *, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise StorageError(f"Could not read {path.name}") from exc
