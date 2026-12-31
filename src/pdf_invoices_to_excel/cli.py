"""Командная строка: python -m pdf_invoices_to_excel samples -o samples/output."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__
from .config import load_settings
from .pipeline import run


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pdf-invoices-to-excel",
        description="Счета, прайс-листы и сканы (PDF, PNG, JPG) -> оформленный Excel с проверкой итогов.",
    )
    p.add_argument("input", type=Path, help="папка с документами или один файл")
    p.add_argument(
        "-o", "--output", type=Path, default=Path("output"), help="папка результата (по умолчанию output)"
    )
    p.add_argument("--xlsx-name", default="invoices.xlsx", help="имя файла Excel")
    p.add_argument("-c", "--config", type=Path, help="YAML с настройками (см. config.example.yaml)")
    p.add_argument("--engine", choices=["auto", "mineru", "pdfplumber"], help="движок извлечения")
    p.add_argument("--tier", choices=["flash", "basic", "standard"], help="уровень качества MinerU")
    p.add_argument("--no-cache", action="store_true", help="не кэшировать результат MinerU")
    p.add_argument("-v", "--verbose", action="store_true", help="подробный вывод")
    p.add_argument("--version", action="version", version=__version__)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
    )
    if not args.verbose:
        logging.getLogger("mineru").setLevel(logging.WARNING)
    try:
        settings = load_settings(args.config)
    except (OSError, ValueError) as exc:
        print(f"Ошибка настроек: {exc}", file=sys.stderr)
        return 2
    if args.engine:
        settings.engine = args.engine
    if args.tier:
        settings.mineru_tier = args.tier
    if args.no_cache:
        settings.cache_dir = ""
    if not args.input.exists():
        print(f"Не найдено: {args.input}", file=sys.stderr)
        return 2

    result = run(args.input, args.output, settings, xlsx_name=args.xlsx_name)
    items = sum(len(i.items) for i in result.invoices)
    print(f"Документов: {len(result.invoices)}, позиций: {items}, замечаний: {len(result.problems)}")
    print(f"Excel: {result.xlsx}")
    print(f"Журнал: {result.log_file}")
    return 1 if result.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
