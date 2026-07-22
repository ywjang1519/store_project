from collections.abc import Sequence

import pytest

from naver_stock_bot.exceptions import AuthorizationError
from naver_stock_bot.slack.adapter import (
    CheckResult,
    ProductView,
    SlackCommandAdapter,
    ThresholdView,
    create_slack_app,
    start_socket_mode,
)


class FakeOperations:
    def __init__(self, *, admin: bool = True) -> None:
        self.admin = admin
        self.calls: list[tuple[object, ...]] = []

    def is_admin(self, user_id: str) -> bool:
        self.calls.append(("is_admin", user_id))
        return self.admin

    def check_now(self, actor_id: str) -> CheckResult:
        self.calls.append(("check_now", actor_id))
        return CheckResult(checked_products=8, low_stock_items=[])

    def show_products(self, query: str) -> Sequence[ProductView]:
        self.calls.append(("show_products", query))
        return [ProductView(10, "Card A", 3, 5)]

    def set_threshold(
        self, channel_product_no: int, threshold: int, actor_id: str
    ) -> ThresholdView:
        self.calls.append(("set_threshold", channel_product_no, threshold, actor_id))
        return ThresholdView(channel_product_no, "Card A", threshold)

    def remove_threshold(self, channel_product_no: int, actor_id: str) -> bool:
        self.calls.append(("remove_threshold", channel_product_no, actor_id))
        return True

    def list_thresholds(self) -> Sequence[ThresholdView]:
        self.calls.append(("list_thresholds",))
        return [ThresholdView(10, "Card A", 5)]

    def add_admin(self, user_id: str, actor_id: str) -> bool:
        self.calls.append(("add_admin", user_id, actor_id))
        return True

    def remove_admin(self, user_id: str, actor_id: str) -> bool:
        self.calls.append(("remove_admin", user_id, actor_id))
        return True

    def list_admins(self) -> Sequence[str]:
        self.calls.append(("list_admins",))
        return ["UADMIN", "UOTHER"]


def invoke(
    adapter: SlackCommandAdapter, text: str, user_id: str = "UADMIN"
) -> tuple[list[str], str]:
    events: list[str] = []
    responses: list[dict[str, str]] = []

    def ack() -> None:
        events.append("ack")

    def respond(**payload: str) -> None:
        events.append("respond")
        responses.append(payload)

    adapter.handle(ack, {"text": text, "user_id": user_id}, respond)
    assert responses[0]["response_type"] == "ephemeral"
    return events, responses[0]["text"]


def test_handler_acks_before_authorization_or_dispatch() -> None:
    operations = FakeOperations(admin=False)
    events, response = invoke(SlackCommandAdapter(operations), "check", "UNOTADMIN")

    assert events == ["ack", "respond"]
    assert operations.calls == [("is_admin", "UNOTADMIN")]
    assert "관리자만" in response


@pytest.mark.parametrize(
    ("command", "operation_name", "response_fragment"),
    [
        ("check", "check_now", "전체 8개"),
        ("show Card A", "show_products", "현재 3개"),
        ("threshold set 10 7", "set_threshold", "7개"),
        ("threshold remove 10", "remove_threshold", "삭제했습니다"),
        ("threshold list", "list_thresholds", "Card A"),
        ("admin add UNEW", "add_admin", "추가했습니다"),
        ("admin remove UOTHER", "remove_admin", "제거했습니다"),
        ("admin list", "list_admins", "<@UOTHER>"),
    ],
)
def test_dispatches_each_structured_command(
    command: str, operation_name: str, response_fragment: str
) -> None:
    operations = FakeOperations()

    events, response = invoke(SlackCommandAdapter(operations), command)

    assert events == ["ack", "respond"]
    assert any(call[0] == operation_name for call in operations.calls)
    assert response_fragment in response


def test_show_and_help_are_available_to_non_admins() -> None:
    operations = FakeOperations(admin=False)

    _, show_response = invoke(SlackCommandAdapter(operations), "show 10", "UMEMBER")
    _, help_response = invoke(SlackCommandAdapter(operations), "help", "UMEMBER")

    assert "Card A" in show_response
    assert "/stock check" in help_response
    assert ("is_admin", "UMEMBER") not in operations.calls


def test_safe_application_error_is_shown_but_unexpected_error_is_hidden() -> None:
    class FailingOperations(FakeOperations):
        def check_now(self, actor_id: str) -> CheckResult:
            raise AuthorizationError("마지막 관리자는 삭제할 수 없습니다.")

        def show_products(self, query: str) -> Sequence[ProductView]:
            raise RuntimeError("xoxb-secret-value")

    adapter = SlackCommandAdapter(FailingOperations())

    _, safe_response = invoke(adapter, "check")
    _, hidden_response = invoke(adapter, "show Card")

    assert "마지막 관리자" in safe_response
    assert "xoxb-secret-value" not in hidden_response


def test_app_and_socket_handler_are_injectable_without_network() -> None:
    class FakeApp:
        def __init__(self, **kwargs: object) -> None:
            self.kwargs = kwargs
            self.commands: dict[str, object] = {}

        def command(self, name: str):  # type: ignore[no-untyped-def]
            def register(handler: object) -> object:
                self.commands[name] = handler
                return handler

            return register

    started: list[tuple[FakeApp, str]] = []

    class FakeHandler:
        def __init__(self, app: FakeApp, token: str) -> None:
            started.append((app, token))

        def start(self) -> None:
            started.append((started[0][0], "started"))

    app = create_slack_app(
        "xoxb-test",
        FakeOperations(),
        app_factory=FakeApp,
        client="client",
    )
    assert app.kwargs == {"token": "xoxb-test", "client": "client"}
    assert "/stock" in app.commands

    start_socket_mode(
        "xoxb-test",
        "xapp-test",
        FakeOperations(),
        app_factory=FakeApp,
        handler_factory=FakeHandler,
    )
    assert started[-1][1] == "started"
