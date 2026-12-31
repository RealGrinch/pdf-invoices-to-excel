"""Разбор счёта/прайс-листа из извлечённого текста и таблиц."""

from __future__ import annotations

import re
from decimal import Decimal

from .models import ExtractedDocument, Invoice, LineItem
from .numbers import clean_cell, looks_like_number, parse_date, parse_number

DOC_TYPES = [
    (re.compile(r"сч[её]т[-\s]фактура", re.I), "Счёт-фактура"),
    (re.compile(r"сч[её]т\s+на\s+оплату|сч[её]т\s*№", re.I), "Счёт на оплату"),
    (re.compile(r"прайс[-\s]?лист", re.I), "Прайс-лист"),
    (re.compile(r"товарная\s+накладная|накладная", re.I), "Накладная"),
    (re.compile(r"универсальный\s+передаточный|\bупд\b", re.I), "УПД"),
    (re.compile(r"\bакт\b", re.I), "Акт"),
]

HEADER_WORDS = {
    "row_no": ("№", "n", "no", "п/п", "номер"),
    "code": ("код", "артикул", "арт."),
    "name": ("наименование", "товар", "работы", "услуги", "название", "номенклатура", "описание"),
    "quantity": ("кол-во", "количество", "кол.", "колво", "кол"),
    "unit": ("ед.", "ед", "единица", "ед. изм.", "ед.изм."),
    "price": ("цена",),
    "amount": ("сумма", "стоимость"),
}

TOTAL_ROW_RE = re.compile(r"^(итого|всего|в\s*т\.?\s*ч|в том числе|сумма ндс|ндс|к оплате)", re.I)
ORG_RE = re.compile(
    r"((?:ООО|ОАО|ЗАО|ПАО|АО|НАО|ИП|Общество с ограниченной ответственностью|"
    r"Индивидуальный предприниматель)\s*[«\"\u201c]?[^,;\n»\"\u201d]+[»\"\u201d]?)",
    re.I,
)
INN_RE = re.compile(r"ИНН\s*[:№]?\s*(\d{12}|\d{10})(?!\d)")
NUM_TOKEN = r"[-+]?\d[\d \u00a0]*(?:[.,]\d{1,2})?"


def _norm(s: str) -> str:
    return clean_cell(s).lower().replace("ё", "е")


def _header_role(cell: str) -> str | None:
    c = _norm(cell)
    if not c:
        return None
    if c in {"№", "n", "no", "nº", "№ п/п", "п/п", "n п/п", "#"}:
        return "row_no"
    for role in ("code", "name", "quantity", "price", "amount", "unit"):
        for word in HEADER_WORDS[role]:
            if c == word or c.startswith(word):
                return role
    return None


def find_header(table: list[list[str]]) -> tuple[int, dict[str, int]] | None:
    for idx, row in enumerate(table[:5]):
        roles: dict[str, int] = {}
        for col, cell in enumerate(row):
            role = _header_role(cell)
            if role and role not in roles:
                roles[role] = col
        if "name" in roles and ("price" in roles or "amount" in roles):
            return idx, roles
    return None


def _cell(row: list[str], roles: dict[str, int], role: str) -> str:
    col = roles.get(role)
    if col is None or col >= len(row):
        return ""
    return clean_cell(row[col])


def parse_items_table(table: list[list[str]]) -> list[LineItem]:
    header = find_header(table)
    if header is None:
        return []
    start, roles = header
    items: list[LineItem] = []
    for row in table[start + 1 :]:
        cells = [clean_cell(c) for c in row]
        if not any(cells):
            continue
        joined = " ".join(c for c in cells if c)
        name = _cell(cells, roles, "name")
        if TOTAL_ROW_RE.match(joined) or TOTAL_ROW_RE.match(name):
            continue
        # Повтор шапки на следующей странице
        if find_header([cells]) is not None:
            continue
        price = parse_number(_cell(cells, roles, "price"))
        amount = parse_number(_cell(cells, roles, "amount"))
        quantity = parse_number(_cell(cells, roles, "quantity"))
        if not name:
            # Иногда название «переезжает» в соседнюю ячейку
            candidates = [c for c in cells if c and not looks_like_number(c)]
            name = max(candidates, key=len) if candidates else ""
        if not name or (price is None and amount is None):
            if items and name and price is None and amount is None and quantity is None:
                items[-1].name = f"{items[-1].name} {name}".strip()  # перенос длинного названия
            continue
        row_no_val = parse_number(_cell(cells, roles, "row_no"))
        items.append(
            LineItem(
                row_no=int(row_no_val) if row_no_val is not None else len(items) + 1,
                name=name,
                quantity=quantity,
                unit=_cell(cells, roles, "unit"),
                price=price,
                amount=amount,
                code=_cell(cells, roles, "code"),
            )
        )
    return items


_TEXT_ITEM_FULL = re.compile(
    rf"^(\d{{1,3}})\s+(?:(\S*\d\S*)\s+)?(.+?)\s+({NUM_TOKEN})\s+([А-Яа-яA-Za-z.]+\.?)\s+"
    rf"({NUM_TOKEN})\s+({NUM_TOKEN})$"
)
_TEXT_ITEM_PRICE = re.compile(
    rf"^(\d{{1,3}})\s+(?:(\S*\d\S*)\s+)?(.+?)\s+([А-Яа-яA-Za-z.]+\.?)\s+({NUM_TOKEN})$"
)


def parse_items_from_text(text: str, price_list: bool) -> list[LineItem]:
    """Запасной разбор позиций построчно, если таблицу не удалось выделить."""
    items: list[LineItem] = []
    for raw in text.splitlines():
        line = clean_cell(raw)
        m = _TEXT_ITEM_FULL.match(line)
        if m:
            no, code, name, qty, unit, price, amount = m.groups()
            items.append(
                LineItem(
                    int(no),
                    name.strip(),
                    parse_number(qty),
                    unit,
                    parse_number(price),
                    parse_number(amount),
                    code or "",
                )
            )
            continue
        if price_list:
            m = _TEXT_ITEM_PRICE.match(line)
            if m:
                no, code, name, unit, price = m.groups()
                items.append(
                    LineItem(int(no), name.strip(), None, unit, parse_number(price), None, code or "")
                )
    return items


def _find_amount_after(text: str, label_re: str) -> Decimal | None:
    m = re.search(label_re + rf"[^\d\n-]{{0,40}}?({NUM_TOKEN})\s*(?:руб|₽|$|\n)", text, re.I | re.M)
    if not m:
        m = re.search(label_re + rf"[^\d\n-]{{0,40}}?({NUM_TOKEN})", text, re.I)
    return parse_number(m.group(1)) if m else None


LABELS_SPLIT = re.compile(
    r"(?=\b(?:поставщик|продавец|исполнитель|покупатель|плательщик|заказчик|основание|грузополучатель)\b)",
    re.I,
)


def _party(lines: list[str], labels: tuple[str, ...]) -> tuple[str, str]:
    # MinerU иногда склеивает «Поставщик …» и «Покупатель …» в одну строку — разрезаем по меткам.
    parts: list[str] = []
    for line in lines:
        parts.extend(x.strip() for x in LABELS_SPLIT.split(line) if x.strip())
    for i, line in enumerate(parts):
        low = _norm(line)
        for label in labels:
            if low.startswith(label):
                chunk = line.split(":", 1)[1] if ":" in line else line[len(label) :]
                # Реквизиты могут продолжаться на следующей строке
                if i + 1 < len(parts) and not INN_RE.search(chunk) and INN_RE.search(parts[i + 1]):
                    chunk += " " + parts[i + 1]
                org = ORG_RE.search(chunk)
                name = clean_cell(org.group(1)) if org else clean_cell(chunk.split(",")[0])
                inn = INN_RE.search(chunk)
                return name.strip(" ,"), inn.group(1) if inn else ""
    return "", ""


def parse_invoice(doc: ExtractedDocument) -> Invoice:
    inv = Invoice(source=doc.source, engine=doc.engine)
    text = doc.text
    lines = [clean_cell(x) for x in text.splitlines() if clean_cell(x)]
    flat = "\n".join(lines)

    for pattern, label in DOC_TYPES:
        if pattern.search(flat):
            inv.doc_type = label
            break

    m = re.search(
        r"(?:сч[её]т(?:[-\s]фактура)?(?:\s+на\s+оплату)?|прайс[-\s]?лист|накладная|упд|акт)"
        r"[^\n№N]{0,30}?(?:№|N|#)\s*([\w\-/]+)",
        flat,
        re.I,
    )
    if m:
        inv.number = m.group(1).strip(".")
        tail = flat[m.end() : m.end() + 60]
        dm = re.search(r"от\s+([^\n]{4,30})", tail, re.I)
        if dm:
            inv.date = parse_date(dm.group(1))
    if not inv.date:
        dm = re.search(
            r"(?:от|дата[:\s])\s*(\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{1,2}\s+[а-яё]+\s+\d{4})", flat, re.I
        )
        if dm:
            inv.date = parse_date(dm.group(1))

    inv.supplier, inv.supplier_inn = _party(
        lines, ("поставщик", "продавец", "исполнитель", "получатель платежа")
    )
    inv.buyer, inv.buyer_inn = _party(lines, ("покупатель", "плательщик", "заказчик"))
    if not inv.supplier:
        # Прайс-лист: организация обычно в первых строках
        for line in lines[:6]:
            org = ORG_RE.search(line)
            if org:
                inv.supplier = clean_cell(org.group(1))
                inn = INN_RE.search(flat)
                inv.supplier_inn = inn.group(1) if inn else ""
                break

    is_price_list = inv.doc_type == "Прайс-лист"
    best: list[LineItem] = []
    for table in doc.tables:
        items = parse_items_table(table)
        if len(items) > len(best):
            best = items
    if not best:
        best = parse_items_from_text(flat, price_list=is_price_list)
    inv.items = best

    inv.total = _find_amount_after(flat, r"(?:всего\s+к\s+оплате|итого\s+к\s+оплате|всего\s+с\s+ндс)")
    inv.subtotal = _find_amount_after(flat, r"(?<!\w)итого(?!\s+к\s+оплате)")
    vat_m = re.search(r"ндс\s*\(?\s*(\d{1,2})\s*%", flat, re.I)
    if vat_m:
        inv.vat_rate = f"{vat_m.group(1)}%"
    elif re.search(r"без\s+(?:налога\s+)?\(?\s*ндс", flat, re.I):
        inv.vat_rate = "без НДС"
    vat_amount = re.search(
        rf"(?:ндс[^\d\n%]{{0,12}}\d{{1,2}}\s*%\)?|сумма\s+ндс)\s*[:\-]?\s*({NUM_TOKEN})\s*(?:руб|₽|$)",
        flat,
        re.I | re.M,
    )
    inv.vat = parse_number(vat_amount.group(1)) if vat_amount else None
    if inv.vat_rate == "без НДС":
        inv.vat = None
    return inv
