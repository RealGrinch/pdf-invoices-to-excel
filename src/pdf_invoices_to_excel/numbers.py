"""Разбор чисел и дат в русском формате."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

_SPACES = "\u00a0\u202f\u2009 "
_NUM_RE = re.compile(rf"^[-+]?\d[\d{_SPACES}.,]*\d$|^[-+]?\d$")

MONTHS = {
    "января": 1,
    "февраля": 2,
    "марта": 3,
    "апреля": 4,
    "мая": 5,
    "июня": 6,
    "июля": 7,
    "августа": 8,
    "сентября": 9,
    "октября": 10,
    "ноября": 11,
    "декабря": 12,
}


def clean_cell(value: object) -> str:
    if value is None:
        return ""
    text = str(value).replace("\u00a0", " ").replace("\u202f", " ")
    return re.sub(r"\s+", " ", text).strip()


def parse_number(value: object) -> Decimal | None:
    """'1 234,56' -> Decimal('1234.56'); '12.5' -> Decimal('12.5'); мусор -> None."""
    text = clean_cell(value)
    if not text:
        return None
    text = re.sub(r"(руб\.?|₽|р\.)$", "", text, flags=re.IGNORECASE).strip()
    text = text.replace("−", "-")
    if not _NUM_RE.match(text):
        return None
    for ch in _SPACES:
        text = text.replace(ch, "")
    if "," in text and "." in text:
        # Последний разделитель — десятичный.
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    else:
        text = text.replace(",", ".")
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def looks_like_number(value: object) -> bool:
    return parse_number(value) is not None


def parse_date(text: str) -> str:
    """Возвращает дату в ISO (yyyy-mm-dd) или пустую строку."""
    text = clean_cell(text).lower()
    m = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", text)
    if m:
        d, mth, y = (int(x) for x in m.groups())
        if y < 100:
            y += 2000
    else:
        m = re.search(r"(\d{1,2})\s+([а-яё]+)\s+(\d{4})", text)
        if not m or m.group(2) not in MONTHS:
            return ""
        d, mth, y = int(m.group(1)), MONTHS[m.group(2)], int(m.group(3))
    try:
        return date(y, mth, d).isoformat()
    except ValueError:
        return ""
