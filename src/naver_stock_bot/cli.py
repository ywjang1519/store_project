from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from slack_sdk import WebClient

from naver_stock_bot.catalog import export_threshold_template, read_threshold_template
from naver_stock_bot.config import AppConfig
from naver_stock_bot.doctor import run_doctor
from naver_stock_bot.logging_utils import configure_logging
from naver_stock_bot.naver import NaverCommerceClient
from naver_stock_bot.service import InventoryService, run_scheduled_check
from naver_stock_bot.slack import SlackAlertPublisher, start_socket_mode
from naver_stock_bot.slack.messages import redact_secrets
from naver_stock_bot.storage import AdminStore, ExcelThresholdStore

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Runtime:
    config: AppConfig
    inventory: NaverCommerceClient
    thresholds: ExcelThresholdStore
    admins: AdminStore
    slack_client: WebClient
    publisher: SlackAlertPublisher
    service: InventoryService


def build_runtime(config: AppConfig) -> Runtime:
    config.stock_data_dir.mkdir(parents=True, exist_ok=True)
    inventory = NaverCommerceClient(config)
    thresholds = ExcelThresholdStore(config.stock_data_dir)
    admins = AdminStore(config.stock_data_dir, initial_admin_ids=config.initial_admin_ids)
    slack_client = WebClient(token=config.slack_bot_token)
    publisher = SlackAlertPublisher(slack_client, config.slack_channel_id)
    service = InventoryService(
        inventory,
        thresholds,
        admins,
        publisher,
        timezone_name=config.timezone,
    )
    return Runtime(
        config=config,
        inventory=inventory,
        thresholds=thresholds,
        admins=admins,
        slack_client=slack_client,
        publisher=publisher,
        service=service,
    )


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Naver inventory Slack bot")
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--check-now", action="store_true", help="run one inventory check")
    actions.add_argument("--serve", action="store_true", help="start Slack Socket Mode")
    actions.add_argument("--doctor", action="store_true", help="validate local and remote setup")
    actions.add_argument(
        "--export-template",
        nargs="?",
        const="",
        metavar="PATH",
        help="export the live product list to an Excel threshold template",
    )
    actions.add_argument(
        "--import-template",
        type=Path,
        metavar="PATH",
        help="bulk import nonblank thresholds from a template",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = create_parser().parse_args(argv)
    try:
        config = AppConfig.from_env(args.env_file)
        configure_logging(config.stock_data_dir, config.log_level)
        runtime = build_runtime(config)

        if args.doctor:
            result = run_doctor(
                config,
                runtime.inventory,
                runtime.thresholds,
                runtime.admins,
                runtime.slack_client,
                env_file=args.env_file,
            )
            print(
                "Doctor OK: "
                f"products={result.product_count}, thresholds={result.threshold_count}, "
                f"admins={result.admin_count}"
            )
            return 0
        if args.check_now:
            return 0 if run_scheduled_check(runtime.service, runtime.publisher) else 1
        if args.serve:
            start_socket_mode(
                config.slack_bot_token,
                config.slack_app_token,
                runtime.service,
                client=runtime.slack_client,
            )
            return 0
        if args.export_template is not None:
            path = (
                Path(args.export_template)
                if args.export_template
                else config.stock_data_dir / "product-template.xlsx"
            )
            export_threshold_template(runtime.service.products(), path)
            print(f"Template exported: {path}")
            return 0
        if args.import_template is not None:
            values = read_threshold_template(args.import_template)
            count = runtime.service.import_thresholds(values)
            print(f"Thresholds imported: {count}")
            return 0
    except Exception as exc:
        LOGGER.exception("Command failed (%s)", type(exc).__name__)
        safe_message = redact_secrets(str(exc))
        print(f"ERROR: {type(exc).__name__}: {safe_message}")
        return 1
    return 2
