import io
import logging

from naver_stock_bot.logging_utils import (
    SecretRedactingFormatter,
    SecretRedactionFilter,
)


def test_secret_redaction_filter_hides_tokens_and_client_secret() -> None:
    record = logging.LogRecord(
        name="test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="tokens xoxb-secret-value xapp-secret-value client_secret=naver-secret",
        args=(),
        exc_info=None,
    )

    SecretRedactionFilter().filter(record)

    assert "secret-value" not in record.getMessage()
    assert "naver-secret" not in record.getMessage()
    assert record.getMessage().count("[REDACTED]") == 3


def test_secret_redacting_formatter_hides_secrets_in_exception_traceback() -> None:
    output = io.StringIO()
    handler = logging.StreamHandler(output)
    handler.setFormatter(SecretRedactingFormatter("%(levelname)s %(message)s"))
    logger = logging.Logger("traceback-redaction")
    logger.addHandler(handler)

    try:
        raise RuntimeError(
            "request failed with xapp-1-traceback-secret "
            "Bearer naver-access-secret "
            "Authorization: Basic proxy-password"
        )
    except RuntimeError:
        logger.exception("inventory lookup failed")

    rendered = output.getvalue()
    assert "Traceback (most recent call last)" in rendered
    assert "RuntimeError" in rendered
    assert "traceback-secret" not in rendered
    assert "naver-access-secret" not in rendered
    assert "proxy-password" not in rendered
    assert rendered.count("[REDACTED]") == 3


def test_secret_redacting_formatter_hides_raw_bearer_and_key_value_secrets() -> None:
    formatter = SecretRedactingFormatter("%(message)s")
    record = logging.LogRecord(
        name="test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg=(
            "Bearer raw-access-token access_token=key-value-token 'client_secret': 'naver-secret'"
        ),
        args=(),
        exc_info=None,
    )

    rendered = formatter.format(record)

    assert "raw-access-token" not in rendered
    assert "key-value-token" not in rendered
    assert "naver-secret" not in rendered
    assert rendered.count("[REDACTED]") == 3


def test_secret_redacting_formatter_hides_prefixed_environment_keys_and_signature() -> None:
    formatter = SecretRedactingFormatter("%(message)s")
    record = logging.LogRecord(
        name="test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg=(
            "NAVER_CLIENT_SECRET=env-secret "
            "client_secret_sign=signature-secret "
            "SLACK_APP_TOKEN=app-label-secret "
            "HTTP_AUTHORIZATION=Bearer header-secret"
        ),
        args=(),
        exc_info=None,
    )

    rendered = formatter.format(record)

    assert "env-secret" not in rendered
    assert "signature-secret" not in rendered
    assert "app-label-secret" not in rendered
    assert "header-secret" not in rendered
    assert rendered.count("[REDACTED]") == 4
