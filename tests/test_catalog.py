from pathlib import Path

import pytest
from openpyxl import load_workbook

from naver_stock_bot.catalog import export_threshold_template, read_threshold_template
from naver_stock_bot.domain import ProductInventory
from naver_stock_bot.exceptions import StorageError


def test_template_roundtrip_imports_only_filled_thresholds(tmp_path: Path) -> None:
    path = tmp_path / "product-template.xlsx"
    products = [
        ProductInventory(1, "Card A", 4, "SALE"),
        ProductInventory(2, "Card B", 2, "SALE"),
    ]
    export_threshold_template(products, path)
    workbook = load_workbook(path)
    sheet = workbook.active
    for row in range(2, 4):
        if sheet.cell(row, 1).value == 2:
            sheet.cell(row, 4).value = 3
    workbook.save(path)
    workbook.close()

    assert read_threshold_template(path) == {2: ("Card B", 3)}


def test_template_writes_formula_like_product_name_as_text(tmp_path: Path) -> None:
    path = tmp_path / "product-template.xlsx"
    formula_like_name = '=HYPERLINK("https://example.invalid", "Card")'

    export_threshold_template(
        [ProductInventory(1, formula_like_name, 4, "SALE")],
        path,
    )

    workbook = load_workbook(path, data_only=False, read_only=True)
    cell = workbook.active["B2"]
    assert cell.value == formula_like_name
    assert cell.data_type == "s"
    workbook.close()


def test_template_rejects_formula_cells(tmp_path: Path) -> None:
    path = tmp_path / "product-template.xlsx"
    export_threshold_template([ProductInventory(1, "Card", 4, "SALE")], path)
    workbook = load_workbook(path)
    workbook.active["D2"] = "=1+2"
    workbook.save(path)
    workbook.close()

    with pytest.raises(StorageError, match="formulas are not allowed in threshold"):
        read_threshold_template(path)
