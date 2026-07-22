from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import Protocol
from zoneinfo import ZoneInfo

from naver_stock_bot.domain import ProductInventory, ThresholdRecord, find_low_stock
from naver_stock_bot.exceptions import AuthorizationError, StockBotError
from naver_stock_bot.ports import AlertPublisher, InventoryProvider, ThresholdStore
from naver_stock_bot.slack import CheckResult, ProductView, SafeOperationError, ThresholdView

LOGGER = logging.getLogger(__name__)


class AdminRepository(Protocol):
    def is_admin(self, slack_user_id: str) -> bool: ...

    def add_admin(self, actor_id: str, slack_user_id: str) -> bool: ...

    def remove_admin(self, actor_id: str, slack_user_id: str) -> bool: ...

    def list_admins(self) -> Sequence[str]: ...


class InventoryService:
    """Coordinate read-only inventory, thresholds, administrators, and Slack output."""

    def __init__(
        self,
        inventory: InventoryProvider,
        thresholds: ThresholdStore,
        admins: AdminRepository,
        publisher: AlertPublisher,
        *,
        timezone_name: str = "Asia/Seoul",
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._inventory = inventory
        self._thresholds = thresholds
        self._admins = admins
        self._publisher = publisher
        zone = ZoneInfo(timezone_name)
        self._clock = clock or (lambda: datetime.now(zone))

    def is_admin(self, user_id: str) -> bool:
        return self._admins.is_admin(user_id)

    def check_now(self, actor_id: str) -> CheckResult:
        if actor_id != "system":
            self._require_admin(actor_id)
        products = list(self._inventory.list_products())
        thresholds = self._thresholds.load()
        low_stock = find_low_stock(products, thresholds)
        checked_at = self._clock()
        self._publisher.post_low_stock(low_stock, checked_at)
        return CheckResult(checked_products=len(products), low_stock_items=low_stock)

    def check_scheduled(self) -> CheckResult:
        return self.check_now("system")

    def show_products(self, query: str) -> Sequence[ProductView]:
        products = self._inventory.list_products()
        thresholds = self._thresholds.load()
        normalized = query.strip().casefold()
        matches = []
        for product in products:
            if normalized.isdigit():
                selected = product.channel_product_no == int(normalized)
            else:
                selected = normalized in product.name.casefold()
            if selected:
                record = thresholds.get(product.channel_product_no)
                matches.append(
                    ProductView(
                        channel_product_no=product.channel_product_no,
                        name=product.name,
                        stock_quantity=product.stock_quantity,
                        threshold=record.threshold if record else None,
                    )
                )
        return sorted(matches, key=lambda item: item.name)[:20]

    def set_threshold(
        self,
        channel_product_no: int,
        threshold: int,
        actor_id: str,
    ) -> ThresholdView:
        self._require_admin(actor_id)
        product = self._find_product(channel_product_no)
        record = self._thresholds.upsert(
            channel_product_no,
            threshold,
            product.name,
            actor_id,
        )
        return _threshold_view(record)

    def remove_threshold(self, channel_product_no: int, actor_id: str) -> bool:
        self._require_admin(actor_id)
        return self._thresholds.remove(channel_product_no, actor_id)

    def list_thresholds(self) -> Sequence[ThresholdView]:
        return [
            _threshold_view(record)
            for record in sorted(
                self._thresholds.load().values(),
                key=lambda item: (item.product_name, item.channel_product_no),
            )
        ]

    def add_admin(self, user_id: str, actor_id: str) -> bool:
        self._require_admin(actor_id)
        return self._admins.add_admin(actor_id, user_id)

    def remove_admin(self, user_id: str, actor_id: str) -> bool:
        self._require_admin(actor_id)
        return self._admins.remove_admin(actor_id, user_id)

    def list_admins(self) -> Sequence[str]:
        return self._admins.list_admins()

    def products(self) -> Sequence[ProductInventory]:
        """Return live inventory for template export and diagnostics."""

        return self._inventory.list_products()

    def import_thresholds(
        self,
        values: Mapping[int, tuple[str, int]],
        *,
        actor_id: str = "excel-import",
    ) -> int:
        """Bulk upsert validated template values and return the imported row count."""

        imported = 0
        for channel_product_no, (product_name, threshold) in values.items():
            self._thresholds.upsert(
                channel_product_no,
                threshold,
                product_name,
                actor_id,
            )
            imported += 1
        return imported

    def _find_product(self, channel_product_no: int) -> ProductInventory:
        for product in self._inventory.list_products():
            if product.channel_product_no == channel_product_no:
                return product
        raise SafeOperationError(f"네이버 상품번호 {channel_product_no}을 찾지 못했습니다.")

    def _require_admin(self, actor_id: str) -> None:
        if not self._admins.is_admin(actor_id):
            raise AuthorizationError(f"Slack user {actor_id!r} is not an administrator")


def run_scheduled_check(service: InventoryService, publisher: AlertPublisher) -> bool:
    """Run one scheduled check, posting a safe error message on final failure."""

    try:
        service.check_scheduled()
        return True
    except Exception as exc:  # all operational failures must reach Slack after retries
        LOGGER.exception("Scheduled inventory check failed (%s)", type(exc).__name__)
        message = str(exc) if isinstance(exc, StockBotError) else type(exc).__name__
        try:
            publisher.post_error(message, service._clock())
        except Exception:
            LOGGER.exception("Could not publish scheduled-check error")
        return False


def _threshold_view(record: ThresholdRecord) -> ThresholdView:
    return ThresholdView(
        channel_product_no=record.channel_product_no,
        product_name=record.product_name,
        threshold=record.threshold,
    )
