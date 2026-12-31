"""Обработка папки документов: извлечение -> разбор -> проверка -> Excel и журнал."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from .config import Settings
from .excel import write_log, write_workbook
from .extract import SUPPORTED_SUFFIXES, ExtractionError, extract_document
from .models import Invoice, Problem
from .parser import parse_invoice
from .validation import validate_invoice

log = logging.getLogger(__name__)


@dataclass
class RunResult:
    invoices: list[Invoice] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    xlsx: Path | None = None
    log_file: Path | None = None

    @property
    def errors(self) -> int:
        return sum(1 for p in self.problems if p.level == "ошибка")


def list_inputs(folder: Path) -> list[Path]:
    if folder.is_file():
        return [folder]
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES)


def process_file(path: Path, settings: Settings, cache_dir: Path | None) -> tuple[Invoice, list[Problem]]:
    try:
        doc = extract_document(path, engine=settings.engine, tier=settings.mineru_tier, cache_dir=cache_dir)
    except ExtractionError as exc:
        inv = Invoice(source=path, engine=settings.engine)
        problem = Problem(file=path.name, level="ошибка", message=f"не удалось прочитать документ: {exc}")
        inv.problems = [problem]
        return inv, [problem]
    except Exception as exc:  # неожиданная ошибка движка не должна останавливать всю папку
        inv = Invoice(source=path, engine=settings.engine)
        problem = Problem(
            file=path.name, level="ошибка", message=f"ошибка извлечения: {type(exc).__name__}: {exc}"
        )
        inv.problems = [problem]
        return inv, [problem]
    inv = parse_invoice(doc)
    return inv, validate_invoice(inv, tolerance=settings.tolerance)


def run(
    input_path: Path, output_dir: Path, settings: Settings, xlsx_name: str = "invoices.xlsx"
) -> RunResult:
    files = list_inputs(input_path)
    result = RunResult()
    if not files:
        result.problems.append(
            Problem(file=str(input_path), level="ошибка", message="не найдено PDF или изображений")
        )
    cache_dir = Path(settings.cache_dir) if settings.cache_dir else None
    for path in files:
        log.info("Обработка %s", path.name)
        inv, problems = process_file(path, settings, cache_dir)
        result.invoices.append(inv)
        result.problems.extend(problems)
        log.info("  %s: позиций %d, статус %s", inv.engine, len(inv.items), inv.status)
    output_dir.mkdir(parents=True, exist_ok=True)
    result.xlsx = write_workbook(
        result.invoices, result.problems, output_dir / xlsx_name, per_document=settings.per_document_sheets
    )
    result.log_file = write_log(result.problems, output_dir / "problems.log")
    return result
