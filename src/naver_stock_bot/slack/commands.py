from __future__ import annotations

import re
import shlex
from dataclasses import dataclass

HELP_TEXT = """*재고 봇 명령어*
`/stock check` — 지금 재고 점검
`/stock show <상품명|상품번호>` — 상품 재고 조회
`/stock threshold set <상품번호> <수량>` — 부족 기준 설정
`/stock threshold remove <상품번호>` — 부족 기준 삭제
`/stock threshold list` — 설정된 기준 목록
`/stock admin add <사용자 ID|@멘션>` — 관리자 추가
`/stock admin remove <사용자 ID|@멘션>` — 관리자 삭제
`/stock admin list` — 관리자 목록
`/stock help` — 도움말"""


ADMIN_ACTIONS = frozenset(
    {
        "check",
        "threshold.set",
        "threshold.remove",
        "threshold.list",
        "admin.add",
        "admin.remove",
        "admin.list",
    }
)

_MEMBER_ID_PATTERN = re.compile(r"^[UW][A-Z0-9]+$")
_MEMBER_MENTION_PATTERN = re.compile(r"^<@([UW][A-Z0-9]+)(?:\|[^>]+)?>$")


class CommandParseError(ValueError):
    """A safe, user-facing command syntax error."""


@dataclass(frozen=True)
class StockCommand:
    action: str
    arguments: tuple[object, ...] = ()

    @property
    def requires_admin(self) -> bool:
        return self.action in ADMIN_ACTIONS


def parse_stock_command(text: str) -> StockCommand:
    """Parse the structured payload of the single ``/stock`` slash command."""

    try:
        tokens = shlex.split(text.strip())
    except ValueError as exc:
        message = "따옴표가 닫히지 않았습니다. `/stock help`를 확인해 주세요."
        raise CommandParseError(message) from exc

    if not tokens or tokens == ["help"]:
        return StockCommand("help")

    root = tokens[0].lower()
    if root == "check" and len(tokens) == 1:
        return StockCommand("check")
    if root == "show" and len(tokens) >= 2:
        return StockCommand("show", (" ".join(tokens[1:]),))
    if root == "threshold":
        return _parse_threshold(tokens[1:])
    if root == "admin":
        return _parse_admin(tokens[1:])

    raise CommandParseError("알 수 없는 명령입니다. `/stock help`를 확인해 주세요.")


def _parse_threshold(tokens: list[str]) -> StockCommand:
    if tokens == ["list"]:
        return StockCommand("threshold.list")
    if len(tokens) == 2 and tokens[0] == "remove":
        return StockCommand("threshold.remove", (_positive_product_number(tokens[1]),))
    if len(tokens) == 3 and tokens[0] == "set":
        product_number = _positive_product_number(tokens[1])
        try:
            threshold = int(tokens[2])
        except ValueError as exc:
            raise CommandParseError("기준 수량은 0 이상의 정수여야 합니다.") from exc
        if threshold < 0:
            raise CommandParseError("기준 수량은 0 이상의 정수여야 합니다.")
        return StockCommand("threshold.set", (product_number, threshold))
    raise CommandParseError("형식이 올바르지 않습니다. `/stock help`를 확인해 주세요.")


def _parse_admin(tokens: list[str]) -> StockCommand:
    if tokens == ["list"]:
        return StockCommand("admin.list")
    if len(tokens) == 2 and tokens[0] in {"add", "remove"}:
        return StockCommand(f"admin.{tokens[0]}", (_member_id(tokens[1]),))
    raise CommandParseError("형식이 올바르지 않습니다. `/stock help`를 확인해 주세요.")


def _positive_product_number(value: str) -> int:
    try:
        product_number = int(value)
    except ValueError as exc:
        raise CommandParseError("상품번호는 양의 정수여야 합니다.") from exc
    if product_number <= 0:
        raise CommandParseError("상품번호는 양의 정수여야 합니다.")
    return product_number


def _member_id(value: str) -> str:
    mention = _MEMBER_MENTION_PATTERN.fullmatch(value)
    member_id = mention.group(1) if mention else value.upper()
    if not _MEMBER_ID_PATTERN.fullmatch(member_id):
        raise CommandParseError("Slack 사용자 ID 또는 @멘션을 입력해 주세요.")
    return member_id
