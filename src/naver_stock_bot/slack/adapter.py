from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from naver_stock_bot.domain import LowStockItem
from naver_stock_bot.exceptions import StockBotError
from naver_stock_bot.slack.commands import (
    HELP_TEXT,
    CommandParseError,
    StockCommand,
    parse_stock_command,
)
from naver_stock_bot.slack.messages import escape_mrkdwn, redact_secrets

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProductView:
    channel_product_no: int
    name: str
    stock_quantity: int
    threshold: int | None


@dataclass(frozen=True)
class ThresholdView:
    channel_product_no: int
    product_name: str
    threshold: int


@dataclass(frozen=True)
class CheckResult:
    checked_products: int
    low_stock_items: Sequence[LowStockItem]


class SafeOperationError(Exception):
    """An application error whose message is safe to show to a Slack user."""


class StockCommandOperations(Protocol):
    """Application callbacks required by the Slack adapter."""

    def is_admin(self, user_id: str) -> bool: ...

    def check_now(self, actor_id: str) -> CheckResult: ...

    def show_products(self, query: str) -> Sequence[ProductView]: ...

    def set_threshold(
        self, channel_product_no: int, threshold: int, actor_id: str
    ) -> ThresholdView: ...

    def remove_threshold(self, channel_product_no: int, actor_id: str) -> bool: ...

    def list_thresholds(self) -> Sequence[ThresholdView]: ...

    def add_admin(self, user_id: str, actor_id: str) -> bool: ...

    def remove_admin(self, user_id: str, actor_id: str) -> bool: ...

    def list_admins(self) -> Sequence[str]: ...


class SlackCommandAdapter:
    def __init__(self, operations: StockCommandOperations) -> None:
        self._operations = operations

    def handle(
        self,
        ack: Callable[[], Any],
        body: dict[str, Any],
        respond: Callable[..., Any],
    ) -> None:
        """Acknowledge immediately, then parse and dispatch one ``/stock`` command."""

        ack()
        user_id = str(body.get("user_id", "")).strip()
        try:
            command = parse_stock_command(str(body.get("text", "")))
            if command.requires_admin and not self._operations.is_admin(user_id):
                self._respond(respond, "이 명령은 등록된 관리자만 사용할 수 있습니다.")
                return
            self._respond(respond, self._dispatch(command, user_id))
        except CommandParseError as exc:
            self._respond(respond, str(exc))
        except (SafeOperationError, StockBotError) as exc:
            self._respond(respond, redact_secrets(str(exc)))
        except Exception as exc:  # Slack must receive a safe response for unexpected failures.
            LOGGER.error("Slack command failed (%s)", type(exc).__name__)
            message = "요청을 처리하지 못했습니다. 로그에서 오류 코드를 확인해 주세요."
            self._respond(
                respond,
                message,
            )

    def _dispatch(self, command: StockCommand, actor_id: str) -> str:
        action = command.action
        arguments = command.arguments
        if action == "help":
            return HELP_TEXT
        if action == "check":
            result = self._operations.check_now(actor_id)
            return (
                f"재고 점검을 완료했습니다. 전체 {result.checked_products}개 중 "
                f"기준 이하 상품은 {len(result.low_stock_items)}개입니다."
            )
        if action == "show":
            return _format_products(self._operations.show_products(str(arguments[0])))
        if action == "threshold.set":
            product_number, threshold = arguments
            record = self._operations.set_threshold(int(product_number), int(threshold), actor_id)
            return (
                f"기준치를 설정했습니다: {escape_mrkdwn(record.product_name)} "
                f"(`{record.channel_product_no}`) → {record.threshold}개"
            )
        if action == "threshold.remove":
            product_number = int(arguments[0])
            removed = self._operations.remove_threshold(product_number, actor_id)
            if removed:
                return f"상품 `{product_number}`의 기준치를 삭제했습니다."
            return f"상품 `{product_number}`에는 설정된 기준치가 없습니다."
        if action == "threshold.list":
            return _format_thresholds(self._operations.list_thresholds())
        if action == "admin.add":
            member_id = str(arguments[0])
            added = self._operations.add_admin(member_id, actor_id)
            return (
                f"<@{member_id}>님을 관리자로 추가했습니다."
                if added
                else f"<@{member_id}>님은 이미 관리자입니다."
            )
        if action == "admin.remove":
            member_id = str(arguments[0])
            removed = self._operations.remove_admin(member_id, actor_id)
            return (
                f"<@{member_id}>님의 관리자 권한을 제거했습니다."
                if removed
                else f"<@{member_id}>님은 관리자가 아닙니다."
            )
        if action == "admin.list":
            admins = self._operations.list_admins()
            return "등록된 관리자: " + ", ".join(f"<@{admin}>" for admin in admins)
        raise RuntimeError("unreachable command action")

    @staticmethod
    def _respond(respond: Callable[..., Any], text: str) -> None:
        respond(text=text, response_type="ephemeral")


def create_slack_app(
    bot_token: str,
    operations: StockCommandOperations,
    *,
    app_factory: Callable[..., Any] | None = None,
    client: Any | None = None,
) -> Any:
    """Create a Bolt app with the single ``/stock`` command registered."""

    if app_factory is None:
        from slack_bolt import App

        app_factory = App
    kwargs: dict[str, Any] = {"token": bot_token}
    if client is not None:
        kwargs["client"] = client
    app = app_factory(**kwargs)
    app.command("/stock")(SlackCommandAdapter(operations).handle)
    return app


def start_socket_mode(
    bot_token: str,
    app_token: str,
    operations: StockCommandOperations,
    *,
    app_factory: Callable[..., Any] | None = None,
    client: Any | None = None,
    handler_factory: Callable[[Any, str], Any] | None = None,
) -> None:
    """Start the blocking Socket Mode event loop with xoxb/xapp credentials."""

    if not bot_token.startswith("xoxb-") or not app_token.startswith("xapp-"):
        raise ValueError("Slack bot/app token 형식이 올바르지 않습니다.")
    app = create_slack_app(
        bot_token,
        operations,
        app_factory=app_factory,
        client=client,
    )
    if handler_factory is None:
        from slack_bolt.adapter.socket_mode import SocketModeHandler

        handler_factory = SocketModeHandler
    handler_factory(app, app_token).start()


def _format_products(products: Sequence[ProductView]) -> str:
    if not products:
        return "조건에 맞는 상품을 찾지 못했습니다."
    lines = ["*상품 재고*"]
    for product in products:
        threshold = "미설정" if product.threshold is None else f"{product.threshold}개"
        lines.append(
            f"• {escape_mrkdwn(product.name)} (`{product.channel_product_no}`): "
            f"현재 {product.stock_quantity}개 / 기준 {threshold}"
        )
    return "\n".join(lines)


def _format_thresholds(records: Sequence[ThresholdView]) -> str:
    if not records:
        return "설정된 재고 기준치가 없습니다."
    lines = ["*재고 기준치*"]
    lines.extend(
        f"• {escape_mrkdwn(record.product_name)} "
        f"(`{record.channel_product_no}`): {record.threshold}개"
        for record in records
    )
    return "\n".join(lines)
