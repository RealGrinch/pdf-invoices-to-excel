"""Извлечение текста и таблиц из документов.

Весь вызов MinerU изолирован в функции :func:`extract_with_mineru`. Остальной код
работает с :class:`ExtractedDocument` и не зависит от MinerU, поэтому разбор счетов
и запись Excel тестируются без моделей MinerU.
"""

from __future__ import annotations

import json
import logging
import re
from html.parser import HTMLParser
from pathlib import Path

from .models import ExtractedDocument

log = logging.getLogger(__name__)

PDF_SUFFIXES = {".pdf"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
SUPPORTED_SUFFIXES = PDF_SUFFIXES | IMAGE_SUFFIXES


class ExtractionError(RuntimeError):
    """Документ не удалось прочитать ни одним движком."""


# --------------------------------------------------------------------------- MinerU


def mineru_available() -> bool:
    try:
        import mineru  # noqa: F401
    except Exception:  # pragma: no cover - зависит от окружения
        return False
    return True


def extract_with_mineru(
    path: Path, tier: str = "standard", cache_dir: Path | None = None
) -> ExtractedDocument:
    """Единственное место, где вызывается MinerU.

    tier="standard" — лёгкие ONNX-модели + локальная VLM через llama.cpp; работает на CPU
    и читает русский текст на сканах. tier="basic" быстрее, но OCR MinerU 4.5 не знает
    кириллицу, поэтому для русских сканов не годится (для PDF с текстовым слоем годится).
    Берём структурированный JSON MinerU (middle_json): в нём, в отличие от Markdown,
    сохраняются колонтитулы, где часто стоит название организации.
    Результат кэшируется в cache_dir, чтобы повторный запуск был быстрым.
    """
    cache_file = None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        stat = path.stat()
        cache_file = cache_dir / f"{path.stem}.{tier}.{stat.st_size}.{int(stat.st_mtime)}.json"

    if cache_file is not None and cache_file.exists():
        payload = cache_file.read_text(encoding="utf-8")
    else:
        from mineru import parse  # импорт внутри функции: MinerU — необязательная зависимость

        result = parse(str(path), tier=tier)
        payload = result.to_json()
        if cache_file is not None:
            cache_file.write_text(payload, encoding="utf-8")
            cache_file.with_suffix(".md").write_text(result.markdown(), encoding="utf-8")

    try:
        text, tables = middle_json_to_text_and_tables(json.loads(payload))
    except (ValueError, KeyError, TypeError):  # неожиданный формат — разбираем Markdown
        from mineru import parse  # pragma: no cover

        text, tables = markdown_to_text_and_tables(parse(str(path), tier=tier).markdown())
    return ExtractedDocument(source=path, engine=f"mineru:{tier}", text=text, tables=tables, markdown=payload)


def middle_json_to_text_and_tables(data: dict) -> tuple[str, list[list[list[str]]]]:
    """middle_json MinerU -> плоский текст (в порядке чтения) + таблицы."""
    text_lines: list[str] = []
    tables: list[list[list[str]]] = []

    def add_text(value: str) -> None:
        for line in str(value).splitlines():
            line = re.sub(r"\s+", " ", line).strip()
            if line:
                text_lines.append(line)

    def walk(node: object) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if not isinstance(node, dict):
            return
        kind = node.get("type", "")
        content = node.get("content")
        if kind == "table_body" and isinstance(content, str):
            rows = parse_html_table(content)
            tables.append(rows)
            for row in rows:
                add_text("  ".join(c for c in row if c))
            return
        if isinstance(content, str):
            add_text(content)
            return
        if isinstance(content, list):
            walk(content)
        for key in ("blocks", "children"):
            if isinstance(node.get(key), list):
                walk(node[key])

    for page in data.get("pages", []):
        walk(page.get("blocks", []))
    return "\n".join(text_lines), tables


# ---------------------------------------------------------------- Markdown / HTML


class _HtmlTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._span = 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []
            colspan = dict(attrs).get("colspan") or "1"
            self._span = int(colspan) if str(colspan).isdigit() else 1
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._cell is not None and self._row is not None:
            value = re.sub(r"\s+", " ", "".join(self._cell)).strip()
            self._row.append(value)
            self._row.extend([""] * (self._span - 1))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def parse_html_table(html: str) -> list[list[str]]:
    parser = _HtmlTableParser()
    parser.feed(html)
    return [row for row in parser.rows if any(cell for cell in row)]


def _split_md_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def markdown_to_text_and_tables(markdown: str) -> tuple[str, list[list[list[str]]]]:
    """Markdown от MinerU -> плоский текст + таблицы (HTML <table> и pipe-таблицы)."""
    tables: list[list[list[str]]] = []
    text_lines: list[str] = []

    def _table_repl(match: re.Match[str]) -> str:
        rows = parse_html_table(match.group(0))
        tables.append(rows)
        # Строки таблицы добавляем и в текст: итоги иногда стоят внутри таблицы.
        for row in rows:
            text_lines.append("  ".join(c for c in row if c))
        return "\n"

    rest = re.sub(r"<table.*?</table>", _table_repl, markdown, flags=re.IGNORECASE | re.DOTALL)

    md_rows: list[list[str]] = []
    for raw in rest.splitlines():
        line = raw.strip()
        if line.startswith("|") and line.count("|") >= 2:
            if re.fullmatch(r"\|[\s:|-]+\|?", line):
                continue  # разделитель заголовка
            md_rows.append(_split_md_row(line))
            text_lines.append("  ".join(c for c in md_rows[-1] if c))
            continue
        if md_rows:
            tables.append(md_rows)
            md_rows = []
        line = re.sub(r"^#+\s*", "", line)
        line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
        line = re.sub(r"<br\s*/?>", " ", line, flags=re.IGNORECASE)
        line = re.sub(r"<[^>]+>", "", line)
        if line:
            text_lines.append(line)
    if md_rows:
        tables.append(md_rows)
    return "\n".join(text_lines), tables


# ---------------------------------------------------------------------- pdfplumber


def pdf_has_text_layer(path: Path, min_chars: int = 40) -> bool:
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        chars = sum(len((page.extract_text() or "").strip()) for page in pdf.pages)
    return chars >= min_chars


def extract_with_pdfplumber(path: Path) -> ExtractedDocument:
    """Запасной движок для PDF с текстовым слоем (без OCR)."""
    import pdfplumber

    if path.suffix.lower() not in PDF_SUFFIXES:
        raise ExtractionError("pdfplumber читает только PDF; для сканов и фото нужен MinerU")

    text_parts: list[str] = []
    tables: list[list[list[str]]] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text_parts.append(page.extract_text() or "")
            for table in page.extract_tables():
                rows = [[(c or "").replace("\n", " ") for c in row] for row in table]
                tables.append([r for r in rows if any(c.strip() for c in r)])
    text = "\n".join(text_parts)
    if len(text.strip()) < 40:
        raise ExtractionError("в PDF нет текстового слоя (похоже на скан) — нужен MinerU с OCR")
    return ExtractedDocument(source=path, engine="pdfplumber", text=text, tables=tables)


# ------------------------------------------------------------------------- выбор


def extract_document(
    path: Path,
    engine: str = "auto",
    tier: str = "standard",
    cache_dir: Path | None = None,
) -> ExtractedDocument:
    """engine: auto | mineru | pdfplumber.

    auto: MinerU, если установлен; иначе pdfplumber для PDF с текстовым слоем.
    """
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ExtractionError(f"неподдерживаемый формат: {suffix}")

    if engine == "pdfplumber":
        return extract_with_pdfplumber(path)
    if engine == "mineru":
        if not mineru_available():
            raise ExtractionError('MinerU не установлен: pip install "mineru>=4.0,<5"')
        return extract_with_mineru(path, tier=tier, cache_dir=cache_dir)

    # auto
    if mineru_available():
        try:
            return extract_with_mineru(path, tier=tier, cache_dir=cache_dir)
        except Exception as exc:  # MinerU упал — пробуем запасной путь для текстовых PDF
            log.warning("MinerU не смог обработать %s: %s", path.name, exc)
            if suffix in IMAGE_SUFFIXES:
                raise ExtractionError(f"MinerU: {exc}") from exc
    return extract_with_pdfplumber(path)


def load_cached_markdown(path: Path) -> ExtractedDocument:
    """Для отладки: разобрать ранее сохранённый Markdown MinerU."""
    text, tables = markdown_to_text_and_tables(path.read_text(encoding="utf-8"))
    return ExtractedDocument(source=path, engine="mineru:cache", text=text, tables=tables)


def dump_json(doc: ExtractedDocument, path: Path) -> None:
    path.write_text(
        json.dumps(
            {"engine": doc.engine, "text": doc.text, "tables": doc.tables}, ensure_ascii=False, indent=2
        ),
        encoding="utf-8",
    )
