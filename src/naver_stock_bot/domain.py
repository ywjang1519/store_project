from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ProductInventory:
    """Product-level stock returned by Naver Commerce."""

    channel_product_no: int
    name: str
    stock_quantity: int
    status_type: str
    seller_management_code: str = ""


@dataclass(frozen=True)
class ThresholdRecord:
    """Administrator-defined alert threshold for one channel product."""

    channel_product_no: int
    threshold: int
    product_name: str
    updated_at: datetime
    updated_by: str


@dataclass(frozen=True)
class LowStockItem:
    """A product whose current stock is at or below its configured threshold."""

    product: ProductInventory
    threshold: ThresholdRecord


def find_low_stock(
    products: Iterable[ProductInventory],
    thresholds: Mapping[int, ThresholdRecord],
) -> list[LowStockItem]:
    """Return monitored products whose quantity is less than or equal to the threshold."""

    result = []
    for product in products:
        threshold = thresholds.get(product.channel_product_no)
        if threshold is not None and product.stock_quantity <= threshold.threshold:
            result.append(LowStockItem(product=product, threshold=threshold))
    return sorted(result, key=lambda item: (item.product.stock_quantity, item.product.name))
