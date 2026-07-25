from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import Cell

from naver_stock_bot._excel import reject_formulas, write_text
from naver_stock_bot.domain import ThresholdRecord
from naver_stock_bot.exceptions import StorageError
from naver_stock_bot.storage._files import AtomicFiles, backup_file, read_json
from naver_stock_bot.storage.audit import AuditLog, utc_now

HEADERS = (
    "channel_product_no",
    "product_name",
    "threshold",
    "updated_at",
    "updated_by",
)


def _record_dict(record: ThresholdRecord | None) -> dict[str, Any] | None:
    if record is None:
        return None
    value = asdict(record)
    value["updated_at"] = record.updated_at.isoformat()
    return value


def _parse_int(value: Any, label: str, row_number: int, *, positive: bool) -> int:
    if isinstance(value, bool):
        raise StorageError(f"Row {row_number}: {label} must be an integer")
    if isinstance(value, int):
        result = value
    elif isinstance(value, float) and value.is_integer():
        result = int(value)
    elif isinstance(value, str):
        try:
            result = int(value.strip())
        except ValueError as exc:
            raise StorageError(f"Row {row_number}: {label} must be an integer") from exc
    else:
        raise StorageError(f"Row {row_number}: {label} must be an integer")
    minimum = 1 if positive else 0
    if result < minimum:
        raise StorageError(f"Row {row_number}: {label} must be at least {minimum}")
    return result


class ExcelThresholdStore:
    """Threshold store synchronized with an administrator-editable Excel workbook.

    The JSON snapshot tracks the last workbook contents that were observed. A changed
    workbook row is imported when ``load`` is called; a subsequent Slack upsert wins
    because it imports first and then writes its requested value.
    """

    def __init__(
        self,
        data_dir: Path | str,
        *,
        clock: Callable[[], datetime] = utc_now,
        files: AtomicFiles | None = None,
        audit: AuditLog | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / "thresholds.xlsx"
        self.state_path = self.data_dir / ".thresholds-state.json"
        self.backup_dir = self.data_dir / "backups"
        self._clock = clock
        self._files = files or AtomicFiles()
        self._audit = audit or AuditLog(self.data_dir, clock=clock)

    def _load_state(self) -> tuple[dict[int, ThresholdRecord], dict[int, dict[str, Any]]]:
        raw = read_json(self.state_path, default={"records": [], "sheet_rows": []})
        if not isinstance(raw, dict):
            raise StorageError("Threshold snapshot has an invalid structure")
        raw_records = raw.get("records", [])
        raw_rows = raw.get("sheet_rows", [])
        if not isinstance(raw_records, list) or not isinstance(raw_rows, list):
            raise StorageError("Threshold snapshot has an invalid structure")
        records: dict[int, ThresholdRecord] = {}
        sheet_rows: dict[int, dict[str, Any]] = {}
        try:
            for value in raw_records:
                record = ThresholdRecord(
                    channel_product_no=int(value["channel_product_no"]),
                    product_name=str(value["product_name"]),
                    threshold=int(value["threshold"]),
                    updated_at=datetime.fromisoformat(value["updated_at"]),
                    updated_by=str(value["updated_by"]),
                )
                records[record.channel_product_no] = record
            for value in raw_rows:
                key = int(value["channel_product_no"])
                sheet_rows[key] = {
                    "channel_product_no": key,
                    "product_name": str(value["product_name"]),
                    "threshold": int(value["threshold"]),
                }
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError("Threshold snapshot contains invalid data") from exc
        return records, sheet_rows

    def _save_state(
        self,
        records: Mapping[int, ThresholdRecord],
        sheet_rows: Mapping[int, dict[str, Any]],
    ) -> None:
        value = {
            "records": [_record_dict(records[key]) for key in sorted(records)],
            "sheet_rows": [sheet_rows[key] for key in sorted(sheet_rows)],
            "version": 1,
        }
        self._files.write_json(self.state_path, value)

    @staticmethod
    def _cell_text(cell: Cell, label: str, row_number: int) -> str:
        if not isinstance(cell.value, str) or not cell.value.strip():
            raise StorageError(f"Row {row_number}: {label} must be a non-empty string")
        return cell.value.strip()

    def _read_workbook(self) -> dict[int, dict[str, Any]]:
        try:
            workbook = load_workbook(self.path, data_only=False, read_only=True)
        except (OSError, ValueError, KeyError) as exc:
            raise StorageError("Could not read thresholds.xlsx") from exc
        try:
            sheet = workbook.active
            header_cells = sheet[1][: len(HEADERS)]
            reject_formulas(header_cells, HEADERS, 1)
            headers = tuple(cell.value for cell in header_cells)
            if headers[: len(HEADERS)] != HEADERS:
                raise StorageError(
                    "thresholds.xlsx has invalid columns; expected " + ", ".join(HEADERS)
                )
            result: dict[int, dict[str, Any]] = {}
            for row_number, cells in enumerate(sheet.iter_rows(min_row=2, max_col=5), start=2):
                reject_formulas(cells, HEADERS, row_number)
                if all(cell.value is None for cell in cells):
                    continue
                key = _parse_int(cells[0].value, "channel_product_no", row_number, positive=True)
                if key in result:
                    raise StorageError(f"Row {row_number}: duplicate channel_product_no {key}")
                name = self._cell_text(cells[1], "product_name", row_number)
                threshold = _parse_int(cells[2].value, "threshold", row_number, positive=False)
                result[key] = {
                    "channel_product_no": key,
                    "product_name": name,
                    "threshold": threshold,
                }
            return result
        finally:
            workbook.close()

    def _write_workbook(self, records: Mapping[int, ThresholdRecord], at: datetime) -> None:
        backup_file(self.path, self.backup_dir, at)

        def write(path: Path) -> None:
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "thresholds"
            sheet.append(HEADERS)
            sheet.freeze_panes = "A2"
            for key in sorted(records):
                record = records[key]
                row_number = sheet.max_row + 1
                sheet.cell(row_number, 1, record.channel_product_no)
                write_text(sheet.cell(row_number, 2), record.product_name)
                sheet.cell(row_number, 3, record.threshold)
                write_text(sheet.cell(row_number, 4), record.updated_at.isoformat())
                write_text(sheet.cell(row_number, 5), record.updated_by)
            workbook.save(path)
            workbook.close()

        self._files.replace_with(self.path, write)

    @staticmethod
    def _sheet_rows(records: Mapping[int, ThresholdRecord]) -> dict[int, dict[str, Any]]:
        return {
            key: {
                "channel_product_no": key,
                "product_name": record.product_name,
                "threshold": record.threshold,
            }
            for key, record in records.items()
        }

    def load(self) -> Mapping[int, ThresholdRecord]:
        records, previous_sheet = self._load_state()
        if not self.path.exists():
            at = self._clock()
            self._write_workbook(records, at)
            current_sheet = self._sheet_rows(records)
            self._save_state(records, current_sheet)
            return dict(records)

        current_sheet = self._read_workbook()
        changed_keys = {
            key
            for key in set(previous_sheet) | set(current_sheet)
            if previous_sheet.get(key) != current_sheet.get(key)
        }
        if not changed_keys:
            return dict(records)

        at = self._clock()
        events: list[tuple[str, int, ThresholdRecord | None, ThresholdRecord | None]] = []
        for key in sorted(changed_keys):
            before = records.get(key)
            row = current_sheet.get(key)
            if row is None:
                records.pop(key, None)
                after = None
                action = "remove"
            else:
                after = ThresholdRecord(
                    channel_product_no=key,
                    product_name=row["product_name"],
                    threshold=row["threshold"],
                    updated_at=at,
                    updated_by="excel",
                )
                records[key] = after
                action = "import" if before is None else "update"
            events.append((action, key, before, after))

        self._save_state(records, current_sheet)
        for action, key, before, after in events:
            self._audit.record(
                action=action,
                entity_type="threshold",
                entity_id=str(key),
                before=_record_dict(before),
                after=_record_dict(after),
                user="excel",
                at=at,
            )
        return dict(records)

    def upsert(
        self,
        channel_product_no: int,
        threshold: int,
        product_name: str,
        updated_by: str,
        updated_at: datetime | None = None,
    ) -> ThresholdRecord:
        channel_product_no = _parse_int(channel_product_no, "channel_product_no", 0, positive=True)
        threshold = _parse_int(threshold, "threshold", 0, positive=False)
        if not isinstance(product_name, str) or not product_name.strip():
            raise ValueError("product_name must be a non-empty string")
        if not isinstance(updated_by, str) or not updated_by.strip():
            raise ValueError("updated_by must be a non-empty string")
        records = dict(self.load())
        at = updated_at or self._clock()
        before = records.get(channel_product_no)
        record = ThresholdRecord(
            channel_product_no=channel_product_no,
            product_name=product_name.strip(),
            threshold=threshold,
            updated_at=at,
            updated_by=updated_by.strip(),
        )
        records[channel_product_no] = record
        sheet_rows = self._sheet_rows(records)
        self._write_workbook(records, at)
        self._save_state(records, sheet_rows)
        self._audit.record(
            action="add" if before is None else "update",
            entity_type="threshold",
            entity_id=str(channel_product_no),
            before=_record_dict(before),
            after=_record_dict(record),
            user=record.updated_by,
            at=at,
        )
        return record

    def remove(self, channel_product_no: int, updated_by: str) -> bool:
        channel_product_no = _parse_int(channel_product_no, "channel_product_no", 0, positive=True)
        if not isinstance(updated_by, str) or not updated_by.strip():
            raise ValueError("updated_by must be a non-empty string")
        records = dict(self.load())
        before = records.get(channel_product_no)
        if before is None:
            return False
        at = self._clock()
        del records[channel_product_no]
        sheet_rows = self._sheet_rows(records)
        self._write_workbook(records, at)
        self._save_state(records, sheet_rows)
        self._audit.record(
            action="remove",
            entity_type="threshold",
            entity_id=str(channel_product_no),
            before=_record_dict(before),
            after=None,
            user=updated_by.strip(),
            at=at,
        )
        return True
