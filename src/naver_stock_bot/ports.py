from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol

from naver_stock_bot.domain import LowStockItem, ProductInventory, ThresholdRecord


class InventoryProvider(Protocol):
    def list_products(self) -> Sequence[ProductInventory]:
        """Return all product-level inventory visible to the configured seller."""


class ThresholdStore(Protocol):
    def load(self) -> Mapping[int, ThresholdRecord]:
        """Load the latest threshold state, importing external spreadsheet edits first."""

    def upsert(
        self,
        channel_product_no: int,
        threshold: int,
        product_name: str,
        updated_by: str,
        updated_at: datetime | None = None,
    ) -> ThresholdRecord:
        """Create or replace one threshold and persist the spreadsheet."""

    def remove(self, channel_product_no: int, updated_by: str) -> bool:
        """Remove one threshold and return whether it existed."""


class AlertPublisher(Protocol):
    def post_low_stock(self, items: Sequence[LowStockItem], checked_at: datetime) -> None:
        """Post one summarized low-stock message."""

    def post_error(self, message: str, checked_at: datetime) -> None:
        """Post an operational error after retries are exhausted."""
