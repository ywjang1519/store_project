from __future__ import annotations

import base64
import time
from collections.abc import Callable, Mapping
from typing import Any

import httpx

from naver_stock_bot.config import AppConfig
from naver_stock_bot.domain import ProductInventory
from naver_stock_bot.exceptions import ExternalServiceError

_DEFAULT_BASE_URL = "https://api.commerce.naver.com/external"
_TOKEN_PATH = "/v1/oauth2/token"
_PRODUCT_SEARCH_PATH = "/v1/products/search"
_PAGE_SIZE = 500
_TOKEN_EXPIRY_MARGIN_SECONDS = 30.0
_TRANSIENT_STATUS_CODES = frozenset({429, *range(500, 600)})

SignatureFactory = Callable[[str, str, int], str]
Clock = Callable[[], float]
Sleeper = Callable[[float], None]


def generate_client_secret_sign(client_id: str, client_secret: str, timestamp_ms: int) -> str:
    """Create the BCrypt-and-Base64 signature required by Naver Commerce OAuth."""

    try:
        import bcrypt
    except ImportError as exc:  # pragma: no cover - depends on installation integrity
        raise ExternalServiceError(
            "BCrypt support is unavailable for Naver authentication"
        ) from exc

    password = f"{client_id}_{timestamp_ms}".encode()
    try:
        hashed = bcrypt.hashpw(password, client_secret.encode())
    except (TypeError, ValueError) as exc:
        raise ExternalServiceError("Naver authentication credentials are invalid") from exc
    return base64.b64encode(hashed).decode("ascii")


class NaverCommerceClient:
    """Fetch product-level inventory without modifying Naver Commerce resources."""

    def __init__(
        self,
        config: AppConfig,
        *,
        http_client: httpx.Client | None = None,
        base_url: str = _DEFAULT_BASE_URL,
        signature_factory: SignatureFactory = generate_client_secret_sign,
        clock: Clock = time.time,
        sleep: Sleeper = time.sleep,
    ) -> None:
        self._client_id = config.naver_client_id
        self._client_secret = config.naver_client_secret
        self._retry_attempts = config.retry_attempts
        self._retry_base_seconds = config.retry_base_seconds
        self._signature_factory = signature_factory
        self._clock = clock
        self._sleep = sleep
        self._base_url = base_url.rstrip("/")
        self._client = http_client or httpx.Client(
            base_url=base_url,
            timeout=30.0,
            proxy=config.naver_proxy_url,
        )
        self._owns_client = http_client is None
        self._access_token: str | None = None
        self._token_expires_at = 0.0

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> NaverCommerceClient:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def list_products(self) -> list[ProductInventory]:
        """Return every Smart Store channel product from the paginated search API."""

        products: list[ProductInventory] = []
        page = 1
        while True:
            payload = {"page": page, "size": _PAGE_SIZE, "orderType": "NO"}
            response = self._authorized_product_request(payload)
            data = self._decode_object(response, operation="product search")
            products.extend(self._parse_products(data))

            total_pages = self._required_nonnegative_int(data, "totalPages")
            if total_pages == 0 or page >= total_pages:
                break
            page += 1
        return products

    def _authorized_product_request(self, payload: Mapping[str, object]) -> httpx.Response:
        token = self._get_access_token()
        response = self._request_with_retries(
            "POST",
            _PRODUCT_SEARCH_PATH,
            operation="product search",
            headers={"Authorization": f"Bearer {token}"},
            json=dict(payload),
        )
        if response.status_code == 401 and self._response_code(response) == "GW.AUTHN":
            self._invalidate_token()
            token = self._get_access_token()
            response = self._request_with_retries(
                "POST",
                _PRODUCT_SEARCH_PATH,
                operation="product search",
                headers={"Authorization": f"Bearer {token}"},
                json=dict(payload),
            )
        self._raise_for_status(response, operation="product search")
        return response

    def _get_access_token(self) -> str:
        now = self._clock()
        if (
            self._access_token is not None
            and now < self._token_expires_at - _TOKEN_EXPIRY_MARGIN_SECONDS
        ):
            return self._access_token

        timestamp_ms = int(now * 1000)
        signature = self._signature_factory(
            self._client_id,
            self._client_secret,
            timestamp_ms,
        )
        response = self._request_with_retries(
            "POST",
            _TOKEN_PATH,
            operation="authentication",
            data={
                "client_id": self._client_id,
                "timestamp": str(timestamp_ms),
                "grant_type": "client_credentials",
                "client_secret_sign": signature,
                "type": "SELF",
            },
            headers={"Accept": "application/json"},
        )
        self._raise_for_status(response, operation="authentication")
        data = self._decode_object(response, operation="authentication")
        token = data.get("access_token")
        expires_in = data.get("expires_in")
        if not isinstance(token, str) or not token or not _is_positive_number(expires_in):
            raise ExternalServiceError(
                "Naver Commerce authentication returned a malformed response"
            )

        self._access_token = token
        self._token_expires_at = now + float(expires_in)
        return token

    def _invalidate_token(self) -> None:
        self._access_token = None
        self._token_expires_at = 0.0

    def _request_with_retries(
        self,
        method: str,
        path: str,
        *,
        operation: str,
        **kwargs: Any,
    ) -> httpx.Response:
        for attempt in range(self._retry_attempts):
            try:
                response = self._client.request(method, f"{self._base_url}{path}", **kwargs)
            except httpx.TransportError:
                if attempt + 1 == self._retry_attempts:
                    break
                self._backoff(attempt)
                continue

            if response.status_code not in _TRANSIENT_STATUS_CODES:
                return response
            if attempt + 1 == self._retry_attempts:
                break
            self._backoff(attempt)

        raise ExternalServiceError(
            f"Naver Commerce {operation} failed after {self._retry_attempts} attempts"
        ) from None

    def _backoff(self, attempt: int) -> None:
        self._sleep(self._retry_base_seconds * (2**attempt))

    @staticmethod
    def _raise_for_status(response: httpx.Response, *, operation: str) -> None:
        if response.is_success:
            return
        raise ExternalServiceError(
            f"Naver Commerce {operation} failed with HTTP {response.status_code}"
        )

    @staticmethod
    def _response_code(response: httpx.Response) -> str | None:
        try:
            data = response.json()
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        code = data.get("code")
        return code if isinstance(code, str) else None

    @staticmethod
    def _decode_object(response: httpx.Response, *, operation: str) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError as exc:
            raise ExternalServiceError(
                f"Naver Commerce {operation} returned a malformed response"
            ) from exc
        if not isinstance(data, dict):
            raise ExternalServiceError(f"Naver Commerce {operation} returned a malformed response")
        return data

    @staticmethod
    def _parse_products(data: Mapping[str, Any]) -> list[ProductInventory]:
        contents = data.get("contents")
        if not isinstance(contents, list):
            raise ExternalServiceError(
                "Naver Commerce product search returned a malformed response"
            )

        products: list[ProductInventory] = []
        for content in contents:
            if not isinstance(content, dict):
                raise ExternalServiceError(
                    "Naver Commerce product search returned a malformed response"
                )
            channel_products = content.get("channelProducts")
            if not isinstance(channel_products, list):
                raise ExternalServiceError(
                    "Naver Commerce product search returned a malformed response"
                )
            for raw in channel_products:
                if not isinstance(raw, dict):
                    raise ExternalServiceError(
                        "Naver Commerce product search returned a malformed response"
                    )
                if raw.get("channelServiceType") != "STOREFARM":
                    continue
                products.append(NaverCommerceClient._parse_product(raw))
        return products

    @staticmethod
    def _parse_product(raw: Mapping[str, Any]) -> ProductInventory:
        channel_product_no = raw.get("channelProductNo")
        name = raw.get("name")
        stock_quantity = raw.get("stockQuantity")
        status_type = raw.get("statusType")
        seller_management_code = raw.get("sellerManagementCode", "")
        valid = (
            _is_positive_int(channel_product_no)
            and isinstance(name, str)
            and bool(name.strip())
            and _is_nonnegative_int(stock_quantity)
            and isinstance(status_type, str)
            and bool(status_type)
            and isinstance(seller_management_code, str)
        )
        if not valid:
            raise ExternalServiceError(
                "Naver Commerce product search returned a malformed response"
            )
        return ProductInventory(
            channel_product_no=channel_product_no,
            name=name,
            stock_quantity=stock_quantity,
            status_type=status_type,
            seller_management_code=seller_management_code,
        )

    @staticmethod
    def _required_nonnegative_int(data: Mapping[str, Any], key: str) -> int:
        value = data.get(key)
        if not _is_nonnegative_int(value):
            raise ExternalServiceError(
                "Naver Commerce product search returned a malformed response"
            )
        return value


def _is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_nonnegative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_positive_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
