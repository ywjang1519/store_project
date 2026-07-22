from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime

from naver_stock_bot.domain import LowStockItem

_SECRET_PATTERNS = (
    re.compile(r"\bxox(?:a|b|p|r|s)-[A-Za-z0-9-]+", re.IGNORECASE),
    re.compile(r"\bBearer\s+[^\s,;]+", re.IGNORECASE),
    re.compile(r"(?i)(client[_ -]?secret|access[_ -]?token|app[_ -]?token)\s*[:=]\s*[^\s,;]+"),
)


def low_stock_message(
    items: Sequence[LowStockItem], checked_at: datetime
) -> tuple[str, list[dict[str, object]]]:
    """Build one summarized Block Kit payload for all low-stock products."""

    count = len(items)
    text = f"재고 부족 상품 {count}개가 있습니다."
    lines = [
        (
            f"• *{escape_mrkdwn(item.product.name)}* "
            f"(`{item.product.channel_product_no}`) — "
            f"현재 *{item.product.stock_quantity}개* / 기준 *{item.threshold.threshold}개*"
        )
        for item in items
    ]
    blocks: list[dict[str, object]] = [
        {"type": "header", "text": {"type": "plain_text", "text": "재고 부족 알림"}},
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": f"점검 시각: {_format_time(checked_at)} · 부족 상품: {count}개",
                }
            ],
        },
    ]
    for chunk in _chunk_lines(lines):
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": chunk}})
    return text, blocks


def error_message(message: str, checked_at: datetime) -> tuple[str, list[dict[str, object]]]:
    """Build a sanitized operational-error payload without exposing credentials."""

    safe_message = redact_secrets(message).strip() or "알 수 없는 오류"
    text = "네이버 재고 조회에 실패했습니다."
    blocks: list[dict[str, object]] = [
        {"type": "header", "text": {"type": "plain_text", "text": "재고 점검 오류"}},
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*원인:* {escape_mrkdwn(safe_message)}"},
        },
        {
            "type": "context",
            "elements": [{"type": "mrkdwn", "text": f"점검 시각: {_format_time(checked_at)}"}],
        },
    ]
    return text, blocks


def redact_secrets(value: str) -> str:
    redacted = value
    for pattern in _SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def _format_time(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S %Z").rstrip()


def escape_mrkdwn(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _chunk_lines(lines: Sequence[str], maximum: int = 2800) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for line in lines:
        line = line[:maximum]
        added = len(line) + (1 if current else 0)
        if current and length + added > maximum:
            chunks.append("\n".join(current))
            current = []
            length = 0
        current.append(line)
        length += len(line) + (1 if len(current) > 1 else 0)
    if current:
        chunks.append("\n".join(current))
    return chunks
