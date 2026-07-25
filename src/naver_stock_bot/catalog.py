from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from openpyxl import Workbook, load_workbook

from naver_stock_bot._excel import reject_formulas, write_text
from naver_stock_bot.domain import ProductInventory
from naver_stock_bot.exceptions import StorageError

TEMPLATE_HEADERS = (
    "channel_product_no",
    "product_name",
    "current_stock",
    "threshold",
)


def export_threshold_template(products: Sequence[ProductInventory], path: Path) -> Path:
    """Write a product catalog whose blank threshold cells can be filled by administrators."""

    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "products"
    sheet.append(TEMPLATE_HEADERS)
    sheet.freeze_panes = "A2"
    for product in sorted(products, key=lambda item: (item.name, item.channel_product_no)):
        row_number = sheet.max_row + 1
        sheet.cell(row_number, 1, product.channel_product_no)
        write_text(sheet.cell(row_number, 2), product.name)
        sheet.cell(row_number, 3, product.stock_quantity)
    workbook.save(path)
    workbook.close()
    return path


def read_threshold_template(path: Path) -> Mapping[int, tuple[str, int]]:
    """Read nonblank thresholds from an exported template."""

    try:
        workbook = load_workbook(path, data_only=False, read_only=True)
    except (OSError, ValueError, KeyError) as exc:
        raise StorageError(f"Could not read threshold template: {path}") from exc
    try:
        sheet = workbook.active
        header_cells = sheet[1][: len(TEMPLATE_HEADERS)]
        reject_formulas(header_cells, TEMPLATE_HEADERS, 1)
        headers = tuple(cell.value for cell in header_cells)
        if headers[: len(TEMPLATE_HEADERS)] != TEMPLATE_HEADERS:
            raise StorageError("Threshold template columns are invalid")
        values: dict[int, tuple[str, int]] = {}
        for row_number, row in enumerate(sheet.iter_rows(min_row=2, max_col=4), start=2):
            reject_formulas(row, TEMPLATE_HEADERS, row_number)
            if row[3].value in (None, ""):
                continue
            try:
                product_no = int(row[0].value)
                product_name = str(row[1].value).strip()
                threshold = int(row[3].value)
            except (TypeError, ValueError) as exc:
                raise StorageError(f"Row {row_number}: invalid product or threshold") from exc
            if product_no <= 0 or threshold < 0 or not product_name:
                raise StorageError(f"Row {row_number}: invalid product or threshold")
            if product_no in values:
                raise StorageError(f"Row {row_number}: duplicate product {product_no}")
            values[product_no] = (product_name, threshold)
        return values
    finally:
        workbook.close()
