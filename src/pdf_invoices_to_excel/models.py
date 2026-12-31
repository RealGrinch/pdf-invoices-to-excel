"""Модели данных: извлечённый документ, счёт, позиция, проблема."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path


@dataclass
class ExtractedDocument:
    """Результат работы движка извлечения, не зависящий от конкретного движка.

    text   — весь текст документа построчно (для шапки: номер, дата, поставщик, итоги);
    tables — таблицы как списки строк, каждая строка — список ячеек (строки).
    """

    source: Path
    engine: str
    text: str = ""
    tables: list[list[list[str]]] = field(default_factory=list)
    markdown: str = ""


@dataclass
class LineItem:
    row_no: int | None
    name: str
    quantity: Decimal | None
    unit: str
    price: Decimal | None
    amount: Decimal | None
    code: str = ""


@dataclass
class Problem:
    file: str
    level: str  # "ошибка" | "предупреждение"
    message: str


@dataclass
class Invoice:
    source: Path
    engine: str
    doc_type: str = ""  # "Счёт на оплату", "Прайс-лист", ...
    number: str = ""
    date: str = ""  # ISO yyyy-mm-dd, если удалось разобрать
    supplier: str = ""
    supplier_inn: str = ""
    buyer: str = ""
    buyer_inn: str = ""
    items: list[LineItem] = field(default_factory=list)
    subtotal: Decimal | None = None  # "Итого"
    vat: Decimal | None = None  # "В том числе НДС" / "Сумма НДС"
    vat_rate: str = ""
    total: Decimal | None = None  # "Всего к оплате"
    problems: list[Problem] = field(default_factory=list)

    @property
    def items_sum(self) -> Decimal:
        return sum((i.amount for i in self.items if i.amount is not None), Decimal("0"))

    @property
    def expected_total(self) -> Decimal | None:
        return self.total if self.total is not None else self.subtotal

    @property
    def status(self) -> str:
        if any(p.level == "ошибка" for p in self.problems):
            return "ошибка"
        if self.problems:
            return "проверить"
        return "ок"
