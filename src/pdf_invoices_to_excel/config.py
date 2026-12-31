"""Настройки: значения по умолчанию, YAML-файл, переменные окружения."""

from __future__ import annotations

import os
from dataclasses import dataclass, fields
from decimal import Decimal
from pathlib import Path

import yaml


@dataclass
class Settings:
    engine: str = "auto"  # auto | mineru | pdfplumber
    mineru_tier: str = "standard"  # standard (рекомендуется для русских сканов) | basic | flash
    tolerance: Decimal = Decimal("0.01")
    per_document_sheets: bool = True
    cache_dir: str = ".cache/mineru"


def load_settings(path: Path | None) -> Settings:
    settings = Settings()
    if path is not None:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        known = {f.name for f in fields(Settings)}
        for key, value in data.items():
            if key not in known:
                raise ValueError(f"неизвестный параметр в {path}: {key}")
            if key == "tolerance":
                value = Decimal(str(value))
            setattr(settings, key, value)
    if os.environ.get("INVOICES_ENGINE"):
        settings.engine = os.environ["INVOICES_ENGINE"]
    if settings.engine not in {"auto", "mineru", "pdfplumber"}:
        raise ValueError(f"engine должен быть auto, mineru или pdfplumber, получено: {settings.engine}")
    return settings
