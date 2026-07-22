from __future__ import annotations

from datetime import UTC, datetime

import pytest

from naver_stock_bot.exceptions import AuthorizationError
from naver_stock_bot.storage import AdminStore, AuditLog

NOW = datetime(2026, 7, 23, tzinfo=UTC)


def test_multiple_admins_can_manage_each_other_and_persist(tmp_path) -> None:
    store = AdminStore(tmp_path, initial_admin_ids=("U1",), clock=lambda: NOW)

    assert store.add_admin("U1", "U2") is True
    assert store.add_admin("U1", "U2") is False
    assert AdminStore(tmp_path).list_admins() == ("U1", "U2")
    assert store.remove_admin("U2", "U1") is True
    assert store.list_admins() == ("U2",)


def test_non_admin_is_rejected_and_last_admin_cannot_be_removed(tmp_path) -> None:
    store = AdminStore(tmp_path, initial_admin_ids=("U1",), clock=lambda: NOW)

    with pytest.raises(AuthorizationError, match="not an administrator"):
        store.add_admin("INTRUDER", "U2")
    with pytest.raises(AuthorizationError, match="last administrator"):
        store.remove_admin("U1", "U1")

    assert store.list_admins() == ("U1",)


def test_admin_changes_are_audited_with_actor_and_before_after(tmp_path) -> None:
    audit = AuditLog(tmp_path, clock=lambda: NOW)
    store = AdminStore(
        tmp_path,
        initial_admin_ids=("U1",),
        clock=lambda: NOW,
        audit=audit,
    )
    store.add_admin("U1", "U2")
    store.remove_admin("U2", "U1")

    events = audit.entries()
    assert [event["action"] for event in events] == ["bootstrap", "add", "remove"]
    assert events[1]["user"] == "U1"
    assert events[1]["before"] is None
    assert events[1]["after"] == {"slack_user_id": "U2"}
    assert events[2]["user"] == "U2"
    assert events[2]["before"] == {"slack_user_id": "U1"}
    assert events[2]["after"] is None
