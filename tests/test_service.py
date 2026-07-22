from datetime import UTC, datetime

import pytest

from naver_stock_bot.domain import ProductInventory, ThresholdRecord
from naver_stock_bot.exceptions import AuthorizationError
from naver_stock_bot.service import InventoryService, run_scheduled_check


class FakeInventory:
    def __init__(self, products):
        self.products = products

    def list_products(self):
        return list(self.products)


class FakeThresholds:
    def __init__(self, records=None):
        self.records = records or {}

    def load(self):
        return dict(self.records)

    def upsert(self, product_no, threshold, name, actor, updated_at=None):
        record = ThresholdRecord(
            product_no,
            threshold,
            name,
            updated_at or datetime.now(UTC),
            actor,
        )
        self.records[product_no] = record
        return record

    def remove(self, product_no, actor):
        return self.records.pop(product_no, None) is not None


class FakeAdmins:
    def __init__(self):
        self.admins = {"U1"}

    def is_admin(self, user_id):
        return user_id in self.admins

    def add_admin(self, actor_id, user_id):
        before = len(self.admins)
        self.admins.add(user_id)
        return len(self.admins) > before

    def remove_admin(self, actor_id, user_id):
        if user_id not in self.admins:
            return False
        self.admins.remove(user_id)
        return True

    def list_admins(self):
        return tuple(sorted(self.admins))


class FakePublisher:
    def __init__(self):
        self.alerts = []
        self.errors = []

    def post_low_stock(self, items, checked_at):
        if items:
            self.alerts.append(list(items))

    def post_error(self, message, checked_at):
        self.errors.append(message)


def make_service(*, quantity=2, threshold=3):
    product = ProductInventory(100, "Card A", quantity, "SALE")
    record = ThresholdRecord(100, threshold, "Card A", datetime.now(UTC), "U1")
    publisher = FakePublisher()
    service = InventoryService(
        FakeInventory([product]),
        FakeThresholds({100: record}),
        FakeAdmins(),
        publisher,
        clock=lambda: datetime(2026, 7, 23, tzinfo=UTC),
    )
    return service, publisher


def test_scheduled_check_posts_one_low_stock_summary() -> None:
    service, publisher = make_service()

    result = service.check_scheduled()

    assert result.checked_products == 1
    assert len(result.low_stock_items) == 1
    assert len(publisher.alerts) == 1


def test_no_alert_when_stock_is_above_threshold() -> None:
    service, publisher = make_service(quantity=4, threshold=3)

    service.check_scheduled()

    assert publisher.alerts == []


def test_non_admin_cannot_change_threshold() -> None:
    service, _ = make_service()

    with pytest.raises(AuthorizationError):
        service.set_threshold(100, 5, "U_OTHER")


def test_scheduled_failure_posts_error() -> None:
    service, publisher = make_service()
    service._inventory = FakeInventory([])
    service._inventory.list_products = lambda: (_ for _ in ()).throw(RuntimeError("boom"))

    assert run_scheduled_check(service, publisher) is False
    assert publisher.errors == ["RuntimeError"]
