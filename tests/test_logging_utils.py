import logging

from naver_stock_bot.logging_utils import SecretRedactionFilter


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
