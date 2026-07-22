from pathlib import Path

import pytest

from naver_stock_bot.config import AppConfig
from naver_stock_bot.exceptions import ConfigurationError


def test_config_loads_required_values_from_explicit_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    data_dir = tmp_path / "OneDrive" / "NaverStockBot"
    env_file.write_text(
        "\n".join(
            [
                "NAVER_CLIENT_ID=id",
                "NAVER_CLIENT_SECRET=secret",
                "SLACK_BOT_TOKEN=xoxb-test",
                "SLACK_APP_TOKEN=xapp-test",
                "SLACK_CHANNEL_ID=C123",
                f"STOCK_DATA_DIR={data_dir}",
                "INITIAL_ADMIN_IDS=U1,U2",
            ]
        ),
        encoding="utf-8",
    )

    config = AppConfig.from_env(env_file)

    assert config.stock_data_dir == data_dir
    assert config.initial_admin_ids == frozenset({"U1", "U2"})
    assert "secret" not in repr(config)


def test_config_requires_at_least_one_admin(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "NAVER_CLIENT_ID=id",
                "NAVER_CLIENT_SECRET=secret",
                "SLACK_BOT_TOKEN=xoxb-test",
                "SLACK_APP_TOKEN=xapp-test",
                "SLACK_CHANNEL_ID=C123",
                f"STOCK_DATA_DIR={tmp_path}",
                "INITIAL_ADMIN_IDS=",
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError, match="INITIAL_ADMIN_IDS"):
        AppConfig.from_env(env_file)
