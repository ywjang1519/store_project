from __future__ import annotations

from collections.abc import Iterable, Sequence

from openpyxl.cell.cell import Cell
from openpyxl.cell.read_only import EmptyCell, ReadOnlyCell

from naver_stock_bot.exceptions import StorageError


def write_text(cell: Cell, value: str) -> None:
    """Write an exact string without allowing openpyxl to infer a formula."""

    cell.value = value
    cell.data_type = "s"


def reject_formulas(
    cells: Iterable[Cell | ReadOnlyCell | EmptyCell],
    labels: Sequence[str],
    row_number: int,
) -> None:
    """Reject formulas in administrator-editable workbook cells."""

    for cell, label in zip(cells, labels, strict=False):
        if cell.data_type == "f":
            raise StorageError(f"Row {row_number}: formulas are not allowed in {label}")
