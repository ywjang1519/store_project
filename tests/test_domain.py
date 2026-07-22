from datetime import UTC, datetime

from naver_stock_bot.domain import ProductInventory, ThresholdRecord, find_low_stock


def test_find_low_stock_includes_quantity_equal_to_threshold() -> None:
    products = [ProductInventory(10, "Card A", 5, "SALE")]
    thresholds = {10: ThresholdRecord(10, 5, "Card A", datetime.now(UTC), "U_ADMIN")}

    result = find_low_stock(products, thresholds)

    assert [item.product.channel_product_no for item in result] == [10]


def test_find_low_stock_ignores_unconfigured_products() -> None:
    products = [ProductInventory(11, "Card B", 0, "OUTOFSTOCK")]

    assert find_low_stock(products, {}) == []
