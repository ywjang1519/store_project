from pathlib import Path

from openpyxl import load_workbook

from naver_stock_bot.catalog import export_threshold_template, read_threshold_template
from naver_stock_bot.domain import ProductInventory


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
