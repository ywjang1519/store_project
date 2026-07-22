from pathlib import Path

import pytest

from naver_stock_bot.config import AppConfig
from naver_stock_bot.doctor import run_doctor


class Inventory:
    def list_products(self):
        return [object(), object()]


class Thresholds:
    def load(self):
        return {1: object()}


class Admins:
    def list_admins(self):
        return ("U1",)


class Slack:
    def auth_test(self):
        return {"ok": True}


def config_for(tmp_path: Path) -> AppConfig:
    return AppConfig(
        naver_client_id="id",
        naver_client_secret="secret",
        slack_bot_token="xoxb-test",
        slack_app_token="xapp-test",
        slack_channel_id="C1",
        stock_data_dir=tmp_path / "OneDrive" / "NaverStockBot",
        initial_admin_ids=frozenset({"U1"}),
    )


def test_doctor_reports_counts(tmp_path: Path) -> None:
    config = config_for(tmp_path)

    result = run_doctor(
        config,
        Inventory(),
        Thresholds(),
        Admins(),
        Slack(),
        env_file=tmp_path / ".env",
    )

    assert result.product_count == 2
    assert result.threshold_count == 1
    assert result.admin_count == 1


def test_doctor_rejects_env_inside_onedrive_data(tmp_path: Path) -> None:
    config = config_for(tmp_path)
    env_file = config.stock_data_dir / ".env"

    with pytest.raises(ValueError, match="must not"):
        run_doctor(config, Inventory(), Thresholds(), Admins(), Slack(), env_file=env_file)
