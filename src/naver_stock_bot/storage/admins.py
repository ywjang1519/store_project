from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path

from naver_stock_bot.exceptions import AuthorizationError, StorageError
from naver_stock_bot.storage._files import AtomicFiles, backup_file, read_json
from naver_stock_bot.storage.audit import AuditLog, utc_now


class AdminStore:
    """Persist the Slack user IDs allowed to perform administrative actions."""

    def __init__(
        self,
        data_dir: Path | str,
        *,
        initial_admin_ids: Iterable[str] = (),
        clock: Callable[[], datetime] = utc_now,
        files: AtomicFiles | None = None,
        audit: AuditLog | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / "admins.json"
        self.backup_dir = self.data_dir / "backups"
        self._clock = clock
        self._files = files or AtomicFiles()
        self._audit = audit or AuditLog(self.data_dir, clock=clock)
        initial = {self._validate_id(value) for value in initial_admin_ids}
        if not self.path.exists() and initial:
            at = self._clock()
            self._persist(initial, at)
            for admin_id in sorted(initial):
                self._audit.record(
                    action="bootstrap",
                    entity_type="admin",
                    entity_id=admin_id,
                    before=None,
                    after={"slack_user_id": admin_id},
                    user="system",
                    at=at,
                )

    @staticmethod
    def _validate_id(value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Slack administrator ID must be a non-empty string")
        return value.strip()

    def _load(self) -> set[str]:
        value = read_json(self.path, default={"admins": []})
        if not isinstance(value, dict) or not isinstance(value.get("admins"), list):
            raise StorageError("admins.json has an invalid structure")
        try:
            admins = {self._validate_id(item) for item in value["admins"]}
        except (TypeError, ValueError) as exc:
            raise StorageError("admins.json contains an invalid Slack user ID") from exc
        return admins

    def _persist(self, admins: set[str], at: datetime) -> None:
        backup_file(self.path, self.backup_dir, at)
        self._files.write_json(self.path, {"admins": sorted(admins)})

    @staticmethod
    def _authorize(actor_id: str, admins: set[str]) -> None:
        if actor_id not in admins:
            raise AuthorizationError(f"Slack user {actor_id!r} is not an administrator")

    def list_admins(self) -> tuple[str, ...]:
        return tuple(sorted(self._load()))

    def is_admin(self, slack_user_id: str) -> bool:
        return slack_user_id in self._load()

    def add_admin(self, actor_id: str, slack_user_id: str) -> bool:
        actor_id = self._validate_id(actor_id)
        slack_user_id = self._validate_id(slack_user_id)
        admins = self._load()
        self._authorize(actor_id, admins)
        if slack_user_id in admins:
            return False
        at = self._clock()
        admins.add(slack_user_id)
        self._persist(admins, at)
        self._audit.record(
            action="add",
            entity_type="admin",
            entity_id=slack_user_id,
            before=None,
            after={"slack_user_id": slack_user_id},
            user=actor_id,
            at=at,
        )
        return True

    def remove_admin(self, actor_id: str, slack_user_id: str) -> bool:
        actor_id = self._validate_id(actor_id)
        slack_user_id = self._validate_id(slack_user_id)
        admins = self._load()
        self._authorize(actor_id, admins)
        if slack_user_id not in admins:
            return False
        if len(admins) == 1:
            raise AuthorizationError("The last administrator cannot be removed")
        at = self._clock()
        admins.remove(slack_user_id)
        self._persist(admins, at)
        self._audit.record(
            action="remove",
            entity_type="admin",
            entity_id=slack_user_id,
            before={"slack_user_id": slack_user_id},
            after=None,
            user=actor_id,
            at=at,
        )
        return True
