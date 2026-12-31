"""Запись результата в оформленный .xlsx."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .models import Invoice, Problem

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=13, color="1F4E78")
BOLD = Font(bold=True)
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
MONEY = "#,##0.00"
QTY = "#,##0.###"
STATUS_FILL = {
    "ок": PatternFill("solid", fgColor="E2EFDA"),
    "проверить": PatternFill("solid", fgColor="FFF2CC"),
    "ошибка": PatternFill("solid", fgColor="F8CBAD"),
}
BAD_FILL = PatternFill("solid", fgColor="F8CBAD")

COMBINED_COLUMNS = [
    ("Файл", 31),
    ("Тип", 15),
    ("Номер", 10),
    ("Дата", 12),
    ("Поставщик", 28),
    ("ИНН поставщика", 15),
    ("№", 5),
    ("Код", 11),
    ("Наименование", 44),
    ("Кол-во", 9),
    ("Ед.", 7),
    ("Цена", 12),
    ("Сумма", 14),
]


def _num(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _iso_to_date(value: str) -> date | str:
    try:
        return date.fromisoformat(value) if value else ""
    except ValueError:
        return value


def _header(ws: Worksheet, row: int, titles: list[str]) -> None:
    for col, title in enumerate(titles, start=1):
        cell = ws.cell(row=row, column=col, value=title)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER


def _widths(ws: Worksheet, widths: list[int]) -> None:
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _sheet_name(inv: Invoice, used: set[str]) -> str:
    base = inv.source.stem
    name = "".join("_" if ch in "[]:*?/\\" else ch for ch in base)[:31] or "Документ"
    candidate, n = name, 2
    while candidate.lower() in used:
        suffix = f"_{n}"
        candidate = name[: 31 - len(suffix)] + suffix
        n += 1
    used.add(candidate.lower())
    return candidate


def _write_summary(ws: Worksheet, invoices: list[Invoice]) -> None:
    ws.title = "Сводка"
    titles = [
        "Файл",
        "Движок",
        "Тип",
        "Номер",
        "Дата",
        "Поставщик",
        "ИНН поставщика",
        "Покупатель",
        "Позиций",
        "Сумма строк",
        "Итого по документу",
        "НДС",
        "Ставка НДС",
        "Разница",
        "Статус",
    ]
    _header(ws, 1, titles)
    for r, inv in enumerate(invoices, start=2):
        expected = inv.expected_total
        diff = (inv.items_sum - expected) if expected is not None and inv.items else None
        values = [
            inv.source.name,
            inv.engine,
            inv.doc_type,
            inv.number,
            _iso_to_date(inv.date),
            inv.supplier,
            inv.supplier_inn,
            inv.buyer,
            len(inv.items),
            _num(inv.items_sum) if any(i.amount is not None for i in inv.items) else None,
            _num(expected),
            _num(inv.vat),
            inv.vat_rate,
            _num(diff),
            inv.status,
        ]
        for c, v in enumerate(values, start=1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.border = BORDER
            if c in (10, 11, 12, 14):
                cell.number_format = MONEY
            if c == 5 and isinstance(v, date):
                cell.number_format = "DD.MM.YYYY"
            if c == 7 and v:
                cell.number_format = "@"
        ws.cell(row=r, column=15).fill = STATUS_FILL.get(inv.status, STATUS_FILL["ок"])
    _widths(ws, [31, 16, 15, 10, 12, 28, 15, 28, 9, 14, 18, 12, 11, 12, 11])
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(titles))}{max(len(invoices) + 1, 2)}"


def _write_combined(ws: Worksheet, invoices: list[Invoice]) -> None:
    _header(ws, 1, [c[0] for c in COMBINED_COLUMNS])
    r = 2
    for inv in invoices:
        for item in inv.items:
            values = [
                inv.source.name,
                inv.doc_type,
                inv.number,
                _iso_to_date(inv.date),
                inv.supplier,
                inv.supplier_inn,
                item.row_no,
                item.code,
                item.name,
                _num(item.quantity),
                item.unit,
                _num(item.price),
                _num(item.amount),
            ]
            for c, v in enumerate(values, start=1):
                cell = ws.cell(row=r, column=c, value=v)
                cell.border = BORDER
                if c in (12, 13):
                    cell.number_format = MONEY
                if c == 10:
                    cell.number_format = QTY
                if c == 4 and isinstance(v, date):
                    cell.number_format = "DD.MM.YYYY"
            r += 1
    if r > 2:
        ws.cell(row=r, column=12, value="Итого:").font = BOLD
        total = ws.cell(row=r, column=13, value=f"=SUM(M2:M{r - 1})")
        total.font = BOLD
        total.number_format = MONEY
    _widths(ws, [c[1] for c in COMBINED_COLUMNS])
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:M{max(r - 1, 2)}"


def _write_document(ws: Worksheet, inv: Invoice) -> None:
    ws["A1"] = f"{inv.doc_type or 'Документ'} № {inv.number or '—'}".strip()
    ws["A1"].font = TITLE_FONT
    meta = [
        ("Файл", inv.source.name),
        ("Дата", _iso_to_date(inv.date)),
        ("Поставщик", inv.supplier + (f", ИНН {inv.supplier_inn}" if inv.supplier_inn else "")),
        ("Покупатель", inv.buyer + (f", ИНН {inv.buyer_inn}" if inv.buyer_inn else "")),
        ("Способ извлечения", inv.engine),
    ]
    for i, (k, v) in enumerate(meta, start=2):
        ws.cell(row=i, column=1, value=k).font = BOLD
        cell = ws.cell(row=i, column=2, value=v)
        if isinstance(v, date):
            cell.number_format = "DD.MM.YYYY"

    start = len(meta) + 3
    titles = ["№", "Код", "Наименование", "Кол-во", "Ед.", "Цена", "Сумма"]
    _header(ws, start, titles)
    r = start + 1
    for item in inv.items:
        values = [
            item.row_no,
            item.code,
            item.name,
            _num(item.quantity),
            item.unit,
            _num(item.price),
            _num(item.amount),
        ]
        for c, v in enumerate(values, start=1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.border = BORDER
            if c in (6, 7):
                cell.number_format = MONEY
            if c == 4:
                cell.number_format = QTY
        r += 1
    last = r - 1
    if any(i.amount is not None for i in inv.items):
        ws.cell(row=r, column=6, value="Сумма строк:").font = BOLD
        c = ws.cell(row=r, column=7, value=f"=SUM(G{start + 1}:G{last})")
        c.font = BOLD
        c.number_format = MONEY
        r += 1
    for label, value in (
        ("Итого по документу:", inv.subtotal),
        (f"НДС {inv.vat_rate}:".replace(" :", ":"), inv.vat),
        ("Всего к оплате:", inv.total),
    ):
        if value is None:
            continue
        ws.cell(row=r, column=6, value=label).font = BOLD
        c = ws.cell(row=r, column=7, value=_num(value))
        c.number_format = MONEY
        r += 1
    r += 1
    ws.cell(row=r, column=1, value="Проверка:").font = BOLD
    status = ws.cell(row=r, column=2, value=inv.status)
    status.fill = STATUS_FILL.get(inv.status, STATUS_FILL["ок"])
    for p in inv.problems:
        r += 1
        ws.cell(row=r, column=2, value=f"{p.level}: {p.message}")
    _widths(ws, [24, 30, 46, 9, 7, 20, 15])


def _write_problems(ws: Worksheet, problems: list[Problem]) -> None:
    _header(ws, 1, ["Файл", "Уровень", "Описание"])
    if not problems:
        ws.cell(row=2, column=1, value="Проблем не найдено")
    for r, p in enumerate(problems, start=2):
        for c, v in enumerate((p.file, p.level, p.message), start=1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.border = BORDER
        if p.level == "ошибка":
            ws.cell(row=r, column=2).fill = BAD_FILL
    _widths(ws, [28, 16, 110])
    ws.freeze_panes = "A2"


def write_workbook(
    invoices: list[Invoice], problems: list[Problem], path: Path, per_document: bool = True
) -> Path:
    wb = Workbook()
    _write_summary(wb.active, invoices)
    _write_combined(wb.create_sheet("Все позиции"), invoices)
    if per_document:
        used = {"сводка", "все позиции", "проблемы"}
        for inv in invoices:
            _write_document(wb.create_sheet(_sheet_name(inv, used)), inv)
    _write_problems(wb.create_sheet("Проблемы"), problems)
    for ws in wb.worksheets:
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def write_log(problems: list[Problem], path: Path) -> Path:
    lines = [f"[{p.level}] {p.file}: {p.message}" for p in problems] or ["Проблем не найдено"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
