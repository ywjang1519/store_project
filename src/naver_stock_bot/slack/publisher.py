from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any, Protocol

from naver_stock_bot.domain import LowStockItem
from naver_stock_bot.slack.messages import error_message, low_stock_message


class SlackWebClient(Protocol):
    def chat_postMessage(self, **kwargs: Any) -> Any: ...


class SlackAlertPublisher:
    """Publish exactly one Slack message per inventory result."""

    def __init__(self, client: SlackWebClient, channel_id: str) -> None:
        self._client = client
        self._channel_id = channel_id

    def post_low_stock(self, items: Sequence[LowStockItem], checked_at: datetime) -> None:
        if not items:
            return
        text, blocks = low_stock_message(items, checked_at)
        self._client.chat_postMessage(channel=self._channel_id, text=text, blocks=blocks)

    def post_error(self, message: str, checked_at: datetime) -> None:
        text, blocks = error_message(message, checked_at)
        self._client.chat_postMessage(channel=self._channel_id, text=text, blocks=blocks)
