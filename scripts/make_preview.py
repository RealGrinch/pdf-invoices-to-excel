"""Превью листов Excel для README: рисует значения и оформление ячеек из .xlsx через Pillow.

Запуск: python scripts/make_preview.py samples/output/invoices.xlsx docs/
"""

from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SCALE = 1.5  # пикселей на единицу ширины колонки Excel (примерно 7 px на символ при 96 dpi)


def fmt(cell) -> str:
    v = cell.value
    if v is None:
        return ""
    if isinstance(v, str) and v.startswith("="):
        return v  # формулы подставляются отдельно
    if isinstance(v, datetime | date):
        return v.strftime("%d.%m.%Y")
    if isinstance(v, int | float):
        f = cell.number_format
        if "0.00" in f:
            return f"{v:,.2f}".replace(",", " ")
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v).replace(".", ",")
    return str(v)


def render(ws, formulas: dict, max_row: int | None = None) -> Image.Image:
    rows = min(ws.max_row, max_row or ws.max_row)
    cols = ws.max_column
    widths = []
    for c in range(1, cols + 1):
        w = ws.column_dimensions[get_column_letter(c)].width or 8.43
        widths.append(int(w * 7 * SCALE / 1.0) + 4)
    heights = [int((ws.row_dimensions[r].height or 15) * 96 / 72 * SCALE / 1.0) for r in range(1, rows + 1)]
    pad = 12
    img = Image.new("RGB", (sum(widths) + 2 * pad, sum(heights) + 2 * pad), "white")
    d = ImageDraw.Draw(img)
    size = int(10 * SCALE)
    font = ImageFont.truetype(FONT, size)
    bold = ImageFont.truetype(FONT_B, size)
    title = ImageFont.truetype(FONT_B, int(13 * SCALE))
    y = pad
    for r in range(1, rows + 1):
        x = pad
        h = heights[r - 1]
        for c in range(1, cols + 1):
            cell = ws.cell(row=r, column=c)
            w = widths[c - 1]
            fill = cell.fill.fgColor.rgb if cell.fill and cell.fill.fill_type == "solid" else None
            if isinstance(fill, str) and len(fill) == 8:
                d.rectangle([x, y, x + w, y + h], fill="#" + fill[2:])
            if cell.border and cell.border.left and cell.border.left.style:
                d.rectangle([x, y, x + w, y + h], outline="#BFBFBF")
            text = formulas.get((ws.title, cell.coordinate), fmt(cell))
            if text:
                f = (
                    title
                    if cell.font and cell.font.sz and cell.font.sz >= 13
                    else (bold if cell.font and cell.font.b else font)
                )
                color = (
                    "#FFFFFF"
                    if cell.font and cell.font.color is not None and cell.font.color.rgb == "00FFFFFF"
                    else "#000000"
                )
                tw = d.textlength(text, font=f)
                align_right = isinstance(cell.value, int | float) or (
                    isinstance(cell.value, str) and cell.value.startswith("=")
                )
                if cell.alignment and cell.alignment.horizontal == "center":
                    tx = x + (w - tw) / 2
                elif align_right:
                    tx = x + w - tw - 5
                else:
                    tx = x + 5
                d.text((tx, y + (h - size) / 2 - 2), text, font=f, fill=color)
            x += w
        y += h
    return img


def main() -> None:
    src = Path(sys.argv[1])
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    wb = load_workbook(src)
    values = load_workbook(src, data_only=True)
    formulas: dict = {}
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    v = values[ws.title][cell.coordinate].value
                    formulas[(ws.title, cell.coordinate)] = (
                        fmt(type("C", (), {"value": v, "number_format": cell.number_format})())
                        if v is not None
                        else ""
                    )
    names = {
        "Сводка": "preview_summary.png",
        "Все позиции": "preview_combined.png",
        "schet_147_severny_sklad": "preview_invoice_147.png",
        "Проблемы": "preview_problems.png",
    }
    for sheet, fname in names.items():
        if sheet in wb.sheetnames:
            render(wb[sheet], formulas).save(out / fname)
            print("saved", out / fname)


if __name__ == "__main__":
    main()
