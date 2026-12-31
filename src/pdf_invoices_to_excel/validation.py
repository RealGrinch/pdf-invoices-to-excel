"""Проверки: сумма строк против итога, количество × цена против суммы строки, обязательные поля."""

from __future__ import annotations

from decimal import Decimal

from .models import Invoice, Problem

CENT = Decimal("0.01")


def _fmt(value: Decimal | None) -> str:
    if value is None:
        return "—"
    return f"{value:,.2f}".replace(",", " ").replace(".", ",")


def validate_invoice(inv: Invoice, tolerance: Decimal = CENT) -> list[Problem]:
    file = inv.source.name
    problems: list[Problem] = []

    def add(level: str, message: str) -> None:
        problems.append(Problem(file=file, level=level, message=message))

    if not inv.items:
        add("ошибка", "не найдено ни одной позиции таблицы")
    if not inv.number and inv.doc_type != "Прайс-лист":
        add("предупреждение", "не найден номер документа")
    if not inv.date:
        add("предупреждение", "не найдена дата документа")
    if not inv.supplier:
        add("предупреждение", "не найден поставщик")

    for item in inv.items:
        label = f"строка {item.row_no}: «{item.name[:60]}»"
        if item.quantity is not None and item.price is not None and item.amount is not None:
            calc = (item.quantity * item.price).quantize(CENT)
            if abs(calc - item.amount) > tolerance:
                add(
                    "ошибка",
                    f"{label}: количество × цена = {_fmt(calc)}, а в графе «Сумма» {_fmt(item.amount)}",
                )
        if item.amount is None and inv.doc_type != "Прайс-лист":
            add("предупреждение", f"{label}: не распознана сумма")
        if item.price is None:
            add("предупреждение", f"{label}: не распознана цена")

    expected = inv.expected_total
    if inv.items and any(i.amount is not None for i in inv.items):
        rows_sum = inv.items_sum
        if expected is None:
            if inv.doc_type != "Прайс-лист":
                add("предупреждение", f"не найден итог документа; сумма строк {_fmt(rows_sum)}")
        elif abs(rows_sum - expected) > tolerance:
            add(
                "ошибка",
                f"сумма строк {_fmt(rows_sum)} не совпадает с итогом документа {_fmt(expected)} "
                f"(разница {_fmt(rows_sum - expected)})",
            )
        if (
            inv.subtotal is not None
            and inv.total is not None
            and inv.vat is not None
            and abs(inv.subtotal + inv.vat - inv.total) > tolerance
            and abs(inv.subtotal - inv.total) > tolerance
        ):
            add(
                "предупреждение",
                f"«Итого» {_fmt(inv.subtotal)} + НДС {_fmt(inv.vat)} "
                f"не сходится с «Всего к оплате» {_fmt(inv.total)}",
            )

    inv.problems = problems
    return problems
