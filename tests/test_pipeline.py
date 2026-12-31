"""Тесты разбора и записи Excel. MinerU и его модели не нужны."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook

from pdf_invoices_to_excel.config import Settings, load_settings
from pdf_invoices_to_excel.excel import write_log, write_workbook
from pdf_invoices_to_excel.extract import (
    ExtractionError,
    extract_document,
    markdown_to_text_and_tables,
    middle_json_to_text_and_tables,
)
from pdf_invoices_to_excel.models import ExtractedDocument
from pdf_invoices_to_excel.numbers import parse_date, parse_number
from pdf_invoices_to_excel.parser import parse_invoice
from pdf_invoices_to_excel.pipeline import run
from pdf_invoices_to_excel.validation import validate_invoice

SAMPLES = Path(__file__).resolve().parents[1] / "samples"

INVOICE_TEXT = """АО «Пример-Банк»  БИК  044500000
Счет на оплату № 147 от 12 ноября 2026 г.
Поставщик ООО «Северный Склад», ИНН 7700000001, КПП 770001001 Покупатель ООО «Ромашка Плюс», ИНН 7700000003
Итого: 21 804,50
В том числе НДС 20%: 3 634,08
Всего к оплате: 21 804,50
Всего наименований 6, на сумму 21 804,50 руб."""

INVOICE_TABLE = [
    ["№", "Код", "Товары (работы, услуги)", "Кол-во", "Ед.", "Цена", "Сумма"],
    ["1", "СС-1001", "Бумага офисная А4, 80 г/м², 500 л.", "20", "пач", "389,00", "7 780,00"],
    ["2", "СС-1015", "Картридж лазерный черный", "3", "шт", "2 450,00", "7 350,00"],
    ["3", "СС-2030", "Папка-регистратор 50 мм", "15", "шт", "165,50", "2 482,50"],
    ["4", "СС-3102", "Скотч упаковочный", "24", "шт", "78,00", "1 872,00"],
    ["5", "СС-4420", "Короб архивный", "10", "шт", "142,00", "1 420,00"],
    ["6", "СС-5001", "Доставка по городу", "1", "усл", "900,00", "900,00"],
]

PRICE_TEXT = """ООО «КанцТорг-Пример» ИНН 5000000004, г. Примерный
Прайс-лист № 3 от 01 декабря 2026 г.
Цены указаны в рублях с НДС 20%"""

PRICE_TABLE = [
    ["№", "Артикул", "Наименование", "Ед.", "Цена"],
    ["1", "KT-0012", "Ручка шариковая синяя", "шт", "18,50"],
    ["2", "KT-0013", "Ручка гелевая черная", "шт", "32,00"],
]


def make_doc(text: str, tables: list, name: str = "schet.pdf") -> ExtractedDocument:
    return ExtractedDocument(source=Path(name), engine="test", text=text, tables=tables)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1 234,56", Decimal("1234.56")),
        ("7 780,00", Decimal("7780.00")),
        ("12.5", Decimal("12.5")),
        ("1\u00a0234,5", Decimal("1234.5")),
        ("389,00 руб.", Decimal("389.00")),
        ("1.234,56", Decimal("1234.56")),
        ("шт", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12 ноября 2026 г.", "2026-11-12"),
        ("25.11.2026", "2026-11-25"),
        ("01.12.26", "2026-12-01"),
        ("31 февраля 2026", ""),
        ("без даты", ""),
    ],
)
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


def test_parse_invoice_header_and_items():
    inv = parse_invoice(make_doc(INVOICE_TEXT, [INVOICE_TABLE]))
    assert inv.doc_type == "Счёт на оплату"
    assert inv.number == "147"
    assert inv.date == "2026-11-12"
    assert inv.supplier == "ООО «Северный Склад»"
    assert inv.supplier_inn == "7700000001"
    assert inv.buyer == "ООО «Ромашка Плюс»"
    assert inv.buyer_inn == "7700000003"
    assert len(inv.items) == 6
    assert inv.items[0].name == "Бумага офисная А4, 80 г/м², 500 л."
    assert inv.items[0].quantity == Decimal("20")
    assert inv.items[0].unit == "пач"
    assert inv.items[2].price == Decimal("165.50")
    assert inv.items_sum == Decimal("21804.50")
    assert inv.total == Decimal("21804.50")
    assert inv.vat == Decimal("3634.08")
    assert inv.vat_rate == "20%"
    assert validate_invoice(inv) == []
    assert inv.status == "ок"


def test_ip_inn_12_digits():
    text = (
        "Счет на оплату № 58 от 25.11.2026\nПоставщик ООО «Лавка Бумаги», ИНН 7800000002\n"
        "Покупатель ИП Примеров П. П., ИНН 500000000005\nБез налога (НДС):\nВсего к оплате: 100,00"
    )
    inv = parse_invoice(make_doc(text, []))
    assert inv.buyer == "ИП Примеров П. П."
    assert inv.buyer_inn == "500000000005"
    assert inv.vat_rate == "без НДС"


def test_price_list():
    inv = parse_invoice(make_doc(PRICE_TEXT, [PRICE_TABLE], "price.pdf"))
    assert inv.doc_type == "Прайс-лист"
    assert inv.number == "3"
    assert inv.date == "2026-12-01"
    assert inv.supplier == "ООО «КанцТорг-Пример»"
    assert len(inv.items) == 2
    assert inv.items[1].price == Decimal("32.00")
    assert inv.items[1].amount is None
    assert validate_invoice(inv) == []


def test_total_mismatch_is_error():
    table = [row[:] for row in INVOICE_TABLE]
    table[2][6] = "7 000,00"  # было 7 350,00
    inv = parse_invoice(make_doc(INVOICE_TEXT, [table]))
    problems = validate_invoice(inv)
    messages = " | ".join(p.message for p in problems)
    assert "количество × цена" in messages
    assert "не совпадает с итогом" in messages
    assert inv.status == "ошибка"


def test_missing_items_is_error():
    inv = parse_invoice(make_doc(INVOICE_TEXT, []))
    validate_invoice(inv)
    assert any("ни одной позиции" in p.message for p in inv.problems)


def test_markdown_tables():
    md = """## Счет на оплату № 1 от 01.01.2026

| № | Наименование | Кол-во | Ед. | Цена | Сумма |
| --- | --- | --- | --- | --- | --- |
| 1 | Товар А | 2 | шт | 10,00 | 20,00 |

<table><tr><td>Итого:</td><td colspan="2">20,00</td></tr></table>
"""
    text, tables = markdown_to_text_and_tables(md)
    assert "Счет на оплату № 1" in text
    assert len(tables) == 2
    pipe = next(t for t in tables if t[0][1] == "Наименование")
    html = next(t for t in tables if t[0][0] == "Итого:")
    assert pipe[1] == ["1", "Товар А", "2", "шт", "10,00", "20,00"]
    assert html[0] == ["Итого:", "20,00", ""]


def test_middle_json_includes_header_blocks():
    data = {
        "pages": [
            {
                "blocks": [
                    {
                        "type": "header",
                        "content": [{"type": "text", "content": "ООО «КанцТорг-Пример» ИНН 5000000004"}],
                    },
                    {"type": "paragraph_title", "content": [{"type": "text", "content": "Прайс-лист № 3"}]},
                    {
                        "type": "table",
                        "content": [
                            {
                                "type": "table_body",
                                "content": "<table><tr><td>№</td><td>Наименование</td><td>Цена</td></tr>"
                                "<tr><td>1</td><td>Ручка</td><td>18,50</td></tr></table>",
                            }
                        ],
                    },
                ]
            }
        ]
    }
    text, tables = middle_json_to_text_and_tables(data)
    assert text.splitlines()[0].startswith("ООО «КанцТорг-Пример»")
    assert tables == [[["№", "Наименование", "Цена"], ["1", "Ручка", "18,50"]]]


def test_workbook_sheets(tmp_path):
    inv1 = parse_invoice(make_doc(INVOICE_TEXT, [INVOICE_TABLE], "a.pdf"))
    validate_invoice(inv1)
    inv2 = parse_invoice(make_doc(PRICE_TEXT, [PRICE_TABLE], "b.pdf"))
    validate_invoice(inv2)
    out = write_workbook([inv1, inv2], [], tmp_path / "r.xlsx")
    wb = load_workbook(out)
    assert wb.sheetnames == ["Сводка", "Все позиции", "a", "b", "Проблемы"]
    combined = wb["Все позиции"]
    assert combined.max_row == 1 + 6 + 2 + 1  # шапка + позиции + строка «Итого»
    assert wb["Сводка"]["O2"].value == "ок"
    assert wb["Проблемы"]["A2"].value == "Проблем не найдено"
    log = write_log([], tmp_path / "problems.log")
    assert "Проблем не найдено" in log.read_text(encoding="utf-8")


def test_settings_from_yaml(tmp_path):
    cfg = tmp_path / "c.yaml"
    cfg.write_text("engine: pdfplumber\nmineru_tier: basic\ntolerance: 0.05\n", encoding="utf-8")
    s = load_settings(cfg)
    assert s.engine == "pdfplumber"
    assert s.mineru_tier == "basic"
    assert s.tolerance == Decimal("0.05")
    assert load_settings(None) == Settings()
    bad = tmp_path / "bad.yaml"
    bad.write_text("engine: magic\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_settings(bad)


@pytest.mark.skipif(not (SAMPLES / "schet_147_severny_sklad.pdf").exists(), reason="нет образцов")
def test_pdfplumber_on_sample_pdfs(tmp_path):
    doc = extract_document(SAMPLES / "schet_147_severny_sklad.pdf", engine="pdfplumber")
    inv = parse_invoice(doc)
    assert len(inv.items) == 6
    assert inv.items_sum == inv.total == Decimal("21804.50")
    with pytest.raises(ExtractionError):
        extract_document(SAMPLES / "schet_58_lavka_bumagi_scan.png", engine="pdfplumber")


@pytest.mark.skipif(not (SAMPLES / "price_list_kanctorg.pdf").exists(), reason="нет образцов")
def test_pipeline_pdfplumber(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    for name in ("schet_147_severny_sklad.pdf", "price_list_kanctorg.pdf"):
        (folder / name).write_bytes((SAMPLES / name).read_bytes())
    result = run(folder, tmp_path / "out", Settings(engine="pdfplumber"))
    assert result.xlsx.exists() and result.log_file.exists()
    assert sum(len(i.items) for i in result.invoices) == 18
    assert result.errors == 0
