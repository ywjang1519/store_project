from datetime import UTC, datetime

from naver_stock_bot.domain import LowStockItem, ProductInventory, ThresholdRecord
from naver_stock_bot.slack.messages import error_message, low_stock_message
from naver_stock_bot.slack.publisher import SlackAlertPublisher


def make_item(number: int, name: str, stock: int, threshold: int) -> LowStockItem:
    checked_at = datetime(2026, 7, 23, 1, 2, 3, tzinfo=UTC)
    return LowStockItem(
        product=ProductInventory(number, name, stock, "SALE"),
        threshold=ThresholdRecord(number, threshold, name, checked_at, "UADMIN"),
    )


def block_text(blocks: list[dict[str, object]]) -> str:
    return str(blocks)


def test_low_stock_blocks_include_name_stock_threshold_and_escape_markup() -> None:
    checked_at = datetime(2026, 7, 23, 1, 2, 3, tzinfo=UTC)
    items = [make_item(10, "A <Limited> & Co", 2, 5), make_item(20, "Card B", 0, 1)]

    text, blocks = low_stock_message(items, checked_at)
    rendered = block_text(blocks)

    assert text == "재고 부족 상품 2개가 있습니다."
    assert "A &lt;Limited&gt; &amp; Co" in rendered
    assert "현재 *2개* / 기준 *5개*" in rendered
    assert "Card B" in rendered
    assert "2026-07-23 01:02:03 UTC" in rendered


def test_error_message_redacts_slack_and_bearer_tokens() -> None:
    checked_at = datetime(2026, 7, 23, tzinfo=UTC)

    text, blocks = error_message(
        ("request failed xoxb-this-is-secret xapp-1-also-secret Bearer naver-access-secret"),
        checked_at,
    )
    rendered = block_text(blocks)

    assert text == "네이버 재고 조회에 실패했습니다."
    assert "this-is-secret" not in rendered
    assert "also-secret" not in rendered
    assert "naver-access-secret" not in rendered
    assert rendered.count("[REDACTED]") == 3


def test_publisher_posts_exactly_one_message_to_configured_channel() -> None:
    class FakeClient:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        def chat_postMessage(self, **kwargs: object) -> None:
            self.calls.append(kwargs)

    client = FakeClient()
    publisher = SlackAlertPublisher(client, "C-STOCK")
    checked_at = datetime(2026, 7, 23, tzinfo=UTC)

    publisher.post_low_stock([make_item(10, "Card A", 1, 3)], checked_at)

    assert len(client.calls) == 1
    assert client.calls[0]["channel"] == "C-STOCK"
    assert client.calls[0]["text"] == "재고 부족 상품 1개가 있습니다."


def test_publisher_skips_alert_when_no_products_are_low() -> None:
    class FakeClient:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        def chat_postMessage(self, **kwargs: object) -> None:
            self.calls.append(kwargs)

    client = FakeClient()

    SlackAlertPublisher(client, "C-STOCK").post_low_stock([], datetime.now(UTC))

    assert client.calls == []


def test_publisher_posts_one_sanitized_error_message() -> None:
    class FakeClient:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        def chat_postMessage(self, **kwargs: object) -> None:
            self.calls.append(kwargs)

    client = FakeClient()
    publisher = SlackAlertPublisher(client, "C-STOCK")

    publisher.post_error("client_secret=top-secret", datetime.now(UTC))

    assert len(client.calls) == 1
    assert "top-secret" not in block_text(client.calls[0]["blocks"])  # type: ignore[arg-type]
