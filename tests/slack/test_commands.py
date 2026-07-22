import pytest

from naver_stock_bot.slack.commands import CommandParseError, parse_stock_command


@pytest.mark.parametrize(
    ("text", "action", "arguments"),
    [
        ("", "help", ()),
        ("check", "check", ()),
        ("show 한글 카드 이름", "show", ("한글 카드 이름",)),
        ('show "Card A"', "show", ("Card A",)),
        ("show 123", "show", ("123",)),
        ("threshold set 123 5", "threshold.set", (123, 5)),
        ("threshold remove 123", "threshold.remove", (123,)),
        ("threshold list", "threshold.list", ()),
        ("admin add <@U123ABC>", "admin.add", ("U123ABC",)),
        ("admin remove u456def", "admin.remove", ("U456DEF",)),
        ("admin list", "admin.list", ()),
    ],
)
def test_parse_supported_commands(text: str, action: str, arguments: tuple[object, ...]) -> None:
    command = parse_stock_command(text)

    assert command.action == action
    assert command.arguments == arguments


@pytest.mark.parametrize(
    "text",
    [
        "unknown",
        "check now",
        "show",
        "threshold set 0 5",
        "threshold set 10 -1",
        "threshold remove card",
        "admin add not-a-slack-id",
        'show "unfinished',
    ],
)
def test_parse_rejects_malformed_commands_with_safe_korean_message(text: str) -> None:
    with pytest.raises(CommandParseError) as caught:
        parse_stock_command(text)

    assert caught.value.args[0]
    assert "xox" not in caught.value.args[0]


def test_admin_requirement_is_derived_from_action() -> None:
    assert parse_stock_command("check").requires_admin is True
    assert parse_stock_command("threshold list").requires_admin is True
    assert parse_stock_command("admin list").requires_admin is True
    assert parse_stock_command("show card").requires_admin is False
    assert parse_stock_command("help").requires_admin is False
