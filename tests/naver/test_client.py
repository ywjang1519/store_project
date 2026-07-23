from __future__ import annotations

import base64
import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from naver_stock_bot.config import AppConfig
from naver_stock_bot.exceptions import ExternalServiceError
from naver_stock_bot.naver import NaverCommerceClient, generate_client_secret_sign

BASE_URL = "https://api.commerce.naver.com/external"


class MutableClock:
    def __init__(self, value: float = 1_700_000_000.0) -> None:
        self.value = value

    def __call__(self) -> float:
        return self.value


def make_config(*, attempts: int = 3, base_seconds: float = 0.25) -> AppConfig:
    return AppConfig(
        naver_client_id="client-id",
        naver_client_secret="$2a$04$abcdefghijklmnopqrstuv",
        slack_bot_token="xoxb-test",
        slack_app_token="xapp-test",
        slack_channel_id="C123",
        stock_data_dir=Path("data"),
        initial_admin_ids=frozenset({"U123"}),
        retry_attempts=attempts,
        retry_base_seconds=base_seconds,
    )


def test_builds_owned_http_client_with_configured_proxy(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class StubClient:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

        def close(self) -> None:
            pass

    config = replace(make_config(), naver_proxy_url="socks5://127.0.0.1:8765")
    monkeypatch.setattr(httpx, "Client", StubClient)

    client = NaverCommerceClient(config)
    client.close()

    assert captured["base_url"] == BASE_URL
    assert captured["timeout"] == 30.0
    assert captured["proxy"] == "socks5://127.0.0.1:8765"


def json_response(request: httpx.Request, status: int, body: object) -> httpx.Response:
    return httpx.Response(status, request=request, json=body)


def product_page(*, page: int, total_pages: int, channel_products: list[dict]) -> dict:
    return {
        "contents": [{"channelProducts": channel_products}],
        "page": page,
        "size": 500,
        "totalElements": len(channel_products),
        "totalPages": total_pages,
        "first": page == 1,
        "last": page == total_pages,
    }


def make_client(
    handler,
    *,
    config: AppConfig | None = None,
    clock: MutableClock | None = None,
    sleep=lambda _seconds: None,
) -> NaverCommerceClient:
    http_client = httpx.Client(transport=httpx.MockTransport(handler), base_url=BASE_URL)
    return NaverCommerceClient(
        config or make_config(),
        http_client=http_client,
        signature_factory=lambda client_id, secret, timestamp: "signed",
        clock=clock or MutableClock(),
        sleep=sleep,
    )


def test_lists_all_pages_and_only_smartstore_products_without_status_filter() -> None:
    product_requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/oauth2/token"):
            assert request.headers["content-type"].startswith("application/x-www-form-urlencoded")
            body = request.content.decode()
            assert "grant_type=client_credentials" in body
            assert "type=SELF" in body
            assert make_config().naver_client_secret not in body
            return json_response(request, 200, {"access_token": "token", "expires_in": 10800})

        payload = json.loads(request.content)
        product_requests.append(payload)
        assert request.headers["authorization"] == "Bearer token"
        if payload["page"] == 1:
            return json_response(
                request,
                200,
                product_page(
                    page=1,
                    total_pages=2,
                    channel_products=[
                        {
                            "channelServiceType": "STOREFARM",
                            "channelProductNo": 101,
                            "name": "Sale card",
                            "stockQuantity": 8,
                            "statusType": "SALE",
                            "sellerManagementCode": "CARD-101",
                        },
                        {
                            "channelServiceType": "WINDOW",
                            "channelProductNo": 999,
                            "name": "Window card",
                            "stockQuantity": 2,
                            "statusType": "SALE",
                        },
                    ],
                ),
            )
        return json_response(
            request,
            200,
            product_page(
                page=2,
                total_pages=2,
                channel_products=[
                    {
                        "channelServiceType": "STOREFARM",
                        "channelProductNo": 102,
                        "name": "Suspended card",
                        "stockQuantity": 0,
                        "statusType": "SUSPENSION",
                    },
                    {
                        "channelServiceType": "STOREFARM",
                        "channelProductNo": 103,
                        "name": "Out card",
                        "stockQuantity": 0,
                        "statusType": "OUTOFSTOCK",
                    },
                ],
            ),
        )

    products = make_client(handler).list_products()

    assert [product.channel_product_no for product in products] == [101, 102, 103]
    assert [product.status_type for product in products] == ["SALE", "SUSPENSION", "OUTOFSTOCK"]
    assert product_requests == [
        {"page": 1, "size": 500, "orderType": "NO"},
        {"page": 2, "size": 500, "orderType": "NO"},
    ]


def test_reuses_token_until_expiry_then_refreshes() -> None:
    clock = MutableClock()
    token_count = 0
    authorizations: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_count
        if request.url.path.endswith("/oauth2/token"):
            token_count += 1
            return json_response(
                request,
                200,
                {"access_token": f"token-{token_count}", "expires_in": 100},
            )
        authorizations.append(request.headers["authorization"])
        return json_response(request, 200, product_page(page=1, total_pages=1, channel_products=[]))

    client = make_client(handler, clock=clock)
    client.list_products()
    clock.value += 60
    client.list_products()
    clock.value += 11
    client.list_products()

    assert token_count == 2
    assert authorizations == ["Bearer token-1", "Bearer token-1", "Bearer token-2"]


def test_refreshes_token_once_for_gateway_authentication_failure() -> None:
    token_count = 0
    product_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_count, product_count
        if request.url.path.endswith("/oauth2/token"):
            token_count += 1
            return json_response(
                request,
                200,
                {"access_token": f"token-{token_count}", "expires_in": 10800},
            )
        product_count += 1
        if product_count == 1:
            return json_response(request, 401, {"code": "GW.AUTHN"})
        assert request.headers["authorization"] == "Bearer token-2"
        return json_response(request, 200, product_page(page=1, total_pages=1, channel_products=[]))

    make_client(handler).list_products()

    assert token_count == 2
    assert product_count == 2


@pytest.mark.parametrize("transient_status", [429, 503])
def test_retries_transient_responses_with_exponential_backoff(
    transient_status: int,
) -> None:
    product_attempts = 0
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal product_attempts
        if request.url.path.endswith("/oauth2/token"):
            return json_response(request, 200, {"access_token": "token", "expires_in": 10800})
        product_attempts += 1
        if product_attempts < 3:
            return json_response(request, transient_status, {"code": "TEMPORARY"})
        return json_response(request, 200, product_page(page=1, total_pages=1, channel_products=[]))

    make_client(handler, sleep=delays.append).list_products()

    assert product_attempts == 3
    assert delays == [0.25, 0.5]


def test_retries_authentication_transient_error() -> None:
    token_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_attempts
        if request.url.path.endswith("/oauth2/token"):
            token_attempts += 1
            if token_attempts == 1:
                return json_response(request, 500, {"code": "TEMPORARY"})
            return json_response(request, 200, {"access_token": "token", "expires_in": 10800})
        return json_response(
            request,
            200,
            product_page(page=1, total_pages=1, channel_products=[]),
        )

    make_client(handler).list_products()

    assert token_attempts == 2


def test_retries_network_errors_and_raises_after_exhaustion_without_secrets() -> None:
    secret = make_config().naver_client_secret

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/oauth2/token"):
            return json_response(request, 200, {"access_token": "token", "expires_in": 10800})
        raise httpx.ConnectError(f"network failure {secret}", request=request)

    with pytest.raises(ExternalServiceError) as caught:
        make_client(handler).list_products()

    assert "after 3 attempts" in str(caught.value)
    assert secret not in str(caught.value)


@pytest.mark.parametrize(
    "body",
    [
        {"contents": "not-a-list", "totalPages": 1},
        {"contents": [{}], "totalPages": 1},
        {
            "contents": [
                {
                    "channelProducts": [
                        {
                            "channelServiceType": "STOREFARM",
                            "channelProductNo": 1,
                            "name": "Bad stock",
                            "stockQuantity": "zero",
                            "statusType": "SALE",
                        }
                    ]
                }
            ],
            "totalPages": 1,
        },
        {"contents": [], "totalPages": "one"},
    ],
)
def test_rejects_malformed_product_responses(body: object) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/oauth2/token"):
            return json_response(request, 200, {"access_token": "token", "expires_in": 10800})
        return json_response(request, 200, body)

    with pytest.raises(ExternalServiceError, match="malformed response"):
        make_client(handler).list_products()


def test_rejects_malformed_auth_response_without_echoing_body() -> None:
    secret_marker = "do-not-leak-this"

    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(request, 200, {"access_token": secret_marker})

    with pytest.raises(ExternalServiceError) as caught:
        make_client(handler).list_products()

    assert "malformed response" in str(caught.value)
    assert secret_marker not in str(caught.value)


def test_signature_factory_receives_millisecond_timestamp_and_secret() -> None:
    clock = MutableClock(1_700_000_000.125)
    calls: list[tuple[str, str, int]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/oauth2/token"):
            assert "client_secret_sign=c2lnbmVk" in request.content.decode()
            return json_response(request, 200, {"access_token": "token", "expires_in": 10800})
        return json_response(request, 200, product_page(page=1, total_pages=1, channel_products=[]))

    http_client = httpx.Client(transport=httpx.MockTransport(handler), base_url=BASE_URL)
    client = NaverCommerceClient(
        make_config(),
        http_client=http_client,
        signature_factory=lambda client_id, secret, timestamp: (
            calls.append((client_id, secret, timestamp)) or base64.b64encode(b"signed").decode()
        ),
        clock=clock,
        sleep=lambda _seconds: None,
    )

    client.list_products()

    assert calls == [("client-id", "$2a$04$abcdefghijklmnopqrstuv", 1_700_000_000_125)]


def test_signature_uses_bcrypt_hash_and_standard_base64(monkeypatch) -> None:
    calls: list[tuple[bytes, bytes]] = []

    def hashpw(password: bytes, salt: bytes) -> bytes:
        calls.append((password, salt))
        return b"bcrypt-hash"

    monkeypatch.setitem(sys.modules, "bcrypt", SimpleNamespace(hashpw=hashpw))

    signature = generate_client_secret_sign("client-id", "bcrypt-salt", 1234)

    assert calls == [(b"client-id_1234", b"bcrypt-salt")]
    assert signature == base64.b64encode(b"bcrypt-hash").decode("ascii")


def test_signature_matches_real_bcrypt_vector() -> None:
    signature = generate_client_secret_sign(
        "client-id",
        "$2a$04$PXUmrOfWBv3D4jaZeD4NKu",
        1234,
    )

    assert signature == (
        "JDJhJDA0JFBYVW1yT2ZXQnYzRDRqYVplRDROS3VxUjJLOHNiMVRiSk1XQjU1WmtncXFXVVVFbkNobWRL"
    )
