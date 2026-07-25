from __future__ import annotations

import json
import os
from datetime import UTC, datetime

import pytest
from openpyxl import load_workbook

from naver_stock_bot.exceptions import StorageError
from naver_stock_bot.storage import AuditLog, ExcelThresholdStore
from naver_stock_bot.storage._files import AtomicFiles


def moment(hour: int) -> datetime:
    return datetime(2026, 7, 23, hour, tzinfo=UTC)


def edit_row(path, *, threshold=None, product_name=None) -> None:
    workbook = load_workbook(path)
    sheet = workbook.active
    if product_name is not None:
        sheet["B2"] = product_name
    if threshold is not None:
        sheet["C2"] = threshold
    workbook.save(path)
    workbook.close()


def test_threshold_roundtrip_remove_and_backup(tmp_path) -> None:
    store = ExcelThresholdStore(tmp_path, clock=lambda: moment(1))

    created = store.upsert(123, 5, "Blue Card", "U_ADMIN", updated_at=moment(2))

    assert store.load() == {123: created}
    workbook = load_workbook(tmp_path / "thresholds.xlsx", read_only=True)
    assert list(workbook.active.values) == [
        (
            "channel_product_no",
            "product_name",
            "threshold",
            "updated_at",
            "updated_by",
        ),
        (123, "Blue Card", 5, moment(2).isoformat(), "U_ADMIN"),
    ]
    workbook.close()
    assert list((tmp_path / "backups").glob("thresholds-*.xlsx"))

    assert store.remove(123, "U_ADMIN") is True
    assert store.remove(123, "U_ADMIN") is False
    assert store.load() == {}


def test_external_excel_edit_is_imported_with_detected_time(tmp_path) -> None:
    times = iter((moment(1), moment(2), moment(3), moment(4)))
    store = ExcelThresholdStore(tmp_path, clock=lambda: next(times))
    store.upsert(123, 5, "Blue Card", "U_ADMIN", updated_at=moment(0))

    edit_row(store.path, threshold=9, product_name="Blue Card Revised")
    imported = store.load()[123]

    assert imported.threshold == 9
    assert imported.product_name == "Blue Card Revised"
    assert imported.updated_by == "excel"
    assert imported.updated_at == moment(2)
    # Metadata cells left by a human do not cause the same edit to be imported twice.
    assert store.load()[123] == imported


def test_external_excel_rows_can_be_added_and_removed(tmp_path) -> None:
    store = ExcelThresholdStore(tmp_path, clock=lambda: moment(1))
    store.load()
    workbook = load_workbook(store.path)
    workbook.active.append((456, "New Card", 4, None, None))
    workbook.save(store.path)
    workbook.close()

    assert store.load()[456].updated_by == "excel"

    workbook = load_workbook(store.path)
    workbook.active.delete_rows(2)
    workbook.save(store.path)
    workbook.close()
    assert store.load() == {}


def test_last_detected_change_wins_for_excel_and_slack(tmp_path) -> None:
    times = iter((moment(1), moment(2), moment(3), moment(4), moment(5)))
    store = ExcelThresholdStore(tmp_path, clock=lambda: next(times))
    store.upsert(123, 5, "Card", "U1", updated_at=moment(0))

    edit_row(store.path, threshold=7)
    assert store.load()[123].threshold == 7

    # Upsert imports any outstanding Excel edit first, then the Slack value wins.
    edit_row(store.path, threshold=8)
    slack_record = store.upsert(123, 11, "Card", "U2", updated_at=moment(5))
    assert store.load()[123] == slack_record

    edit_row(store.path, threshold=13)
    assert store.load()[123].threshold == 13


def test_malformed_excel_does_not_change_snapshot(tmp_path) -> None:
    store = ExcelThresholdStore(tmp_path, clock=lambda: moment(1))
    store.upsert(123, 5, "Card", "U1", updated_at=moment(0))
    snapshot_before = store.state_path.read_bytes()
    edit_row(store.path, threshold="not-a-number")

    with pytest.raises(StorageError, match="threshold must be an integer"):
        store.load()

    assert store.state_path.read_bytes() == snapshot_before
    state = json.loads(snapshot_before)
    assert state["records"][0]["threshold"] == 5


def test_formula_like_record_text_is_written_as_text(tmp_path) -> None:
    store = ExcelThresholdStore(tmp_path, clock=lambda: moment(1))
    formula_like_name = '=HYPERLINK("https://example.invalid", "Card")'
    formula_like_user = "=1+2"

    store.upsert(
        123,
        5,
        formula_like_name,
        formula_like_user,
        updated_at=moment(0),
    )

    workbook = load_workbook(store.path, data_only=False, read_only=True)
    name_cell = workbook.active["B2"]
    user_cell = workbook.active["E2"]
    assert (name_cell.value, name_cell.data_type) == (formula_like_name, "s")
    assert (user_cell.value, user_cell.data_type) == (formula_like_user, "s")
    workbook.close()


@pytest.mark.parametrize(
    ("cell", "formula", "label"),
    [
        ("B2", '="Card"', "product_name"),
        ("C2", "=1+2", "threshold"),
    ],
)
def test_formula_cells_are_rejected_without_changing_snapshot(
    tmp_path,
    cell,
    formula,
    label,
) -> None:
    store = ExcelThresholdStore(tmp_path, clock=lambda: moment(1))
    store.upsert(123, 5, "Card", "U1", updated_at=moment(0))
    snapshot_before = store.state_path.read_bytes()

    workbook = load_workbook(store.path)
    workbook.active[cell] = formula
    workbook.save(store.path)
    workbook.close()

    with pytest.raises(StorageError, match=rf"formulas are not allowed in {label}"):
        store.load()

    assert store.state_path.read_bytes() == snapshot_before


def test_excel_lock_is_retried_and_exhaustion_preserves_state(tmp_path) -> None:
    regular = ExcelThresholdStore(tmp_path, clock=lambda: moment(1))
    regular.upsert(123, 5, "Card", "U1", updated_at=moment(0))
    original_snapshot = regular.state_path.read_bytes()
    calls = 0
    sleeps: list[float] = []

    def locked_replace(source, destination) -> None:
        nonlocal calls
        if str(destination).endswith("thresholds.xlsx"):
            calls += 1
            raise PermissionError("Excel has the file open")
        os.replace(source, destination)

    files = AtomicFiles(replace=locked_replace, sleep=sleeps.append, attempts=3, retry_delay=0.1)
    locked = ExcelThresholdStore(tmp_path, clock=lambda: moment(2), files=files)

    with pytest.raises(StorageError, match="close Excel"):
        locked.upsert(123, 10, "Card", "U2", updated_at=moment(2))

    assert calls == 3
    assert sleeps == [0.1, 0.2]
    assert locked.state_path.read_bytes() == original_snapshot
    assert regular.load()[123].threshold == 5


def test_excel_lock_retry_can_recover(tmp_path) -> None:
    regular = ExcelThresholdStore(tmp_path, clock=lambda: moment(1))
    regular.load()
    calls = 0

    def eventually_replace(source, destination) -> None:
        nonlocal calls
        if str(destination).endswith("thresholds.xlsx"):
            calls += 1
            if calls < 3:
                raise PermissionError("Excel has the file open")
        os.replace(source, destination)

    files = AtomicFiles(replace=eventually_replace, sleep=lambda _delay: None, attempts=3)
    store = ExcelThresholdStore(tmp_path, clock=lambda: moment(2), files=files)

    created = store.upsert(123, 5, "Card", "U1")

    assert calls == 3
    assert store.load()[123] == created


def test_threshold_changes_write_complete_audit_records(tmp_path) -> None:
    audit = AuditLog(tmp_path, clock=lambda: moment(1))
    store = ExcelThresholdStore(tmp_path, clock=lambda: moment(1), audit=audit)

    store.upsert(123, 5, "Card", "U1", updated_at=moment(2))
    store.upsert(123, 8, "Card", "U2", updated_at=moment(3))
    store.remove(123, "U3")

    events = audit.entries()
    assert [event["action"] for event in events] == ["add", "update", "remove"]
    assert events[1]["before"]["threshold"] == 5
    assert events[1]["after"]["threshold"] == 8
    assert events[1]["user"] == "U2"
    assert events[1]["at"] == moment(3).isoformat()
    assert events[2]["after"] is None
