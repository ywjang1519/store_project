from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from naver_stock_bot.config import AppConfig
from naver_stock_bot.ports import InventoryProvider, ThresholdStore


@dataclass(frozen=True)
class DoctorResult:
    checks: tuple[str, ...]
    product_count: int
    threshold_count: int
    admin_count: int


def run_doctor(
    config: AppConfig,
    inventory: InventoryProvider,
    thresholds: ThresholdStore,
    admins: Any,
    slack_client: Any,
    *,
    env_file: Path,
) -> DoctorResult:
    """Perform non-mutating remote checks plus safe local initialization."""

    resolved_env = env_file.resolve()
    resolved_data = config.stock_data_dir.resolve()
    if _is_relative_to(resolved_env, resolved_data):
        raise ValueError(".env must not be stored inside the OneDrive data directory")

    config.stock_data_dir.mkdir(parents=True, exist_ok=True)
    checks = ["configuration", "data-directory"]
    records = thresholds.load()
    checks.append("threshold-workbook")
    admin_ids = admins.list_admins()
    if not admin_ids:
        raise ValueError("At least one Slack administrator is required")
    checks.append("administrator-store")
    products = inventory.list_products()
    checks.append("naver-read-only-products")
    slack_client.auth_test()
    checks.append("slack-auth")
    return DoctorResult(
        checks=tuple(checks),
        product_count=len(products),
        threshold_count=len(records),
        admin_count=len(admin_ids),
    )


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False
