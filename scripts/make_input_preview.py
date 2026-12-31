"""Коллаж входных образцов для README: два PDF и скан."""

from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def page(path: Path, height: int) -> Image.Image:
    if path.suffix.lower() == ".pdf":
        img = pdfium.PdfDocument(str(path))[0].render(scale=2).to_pil().convert("RGB")
    else:
        img = Image.open(path).convert("RGB")
    w = int(img.width * height / img.height)
    return img.resize((w, height), Image.LANCZOS)


def main() -> None:
    items = [
        (SAMPLES / "schet_147_severny_sklad.pdf", "Счёт № 147 (PDF)"),
        (SAMPLES / "price_list_kanctorg.pdf", "Прайс-лист № 3 (PDF)"),
        (SAMPLES / "schet_58_lavka_bumagi_scan.png", "Счёт № 58 (скан PNG)"),
    ]
    h, gap, top = 760, 30, 50
    pages = [(page(p, h), label) for p, label in items]
    width = sum(im.width for im, _ in pages) + gap * (len(pages) + 1)
    canvas = Image.new("RGB", (width, h + top + gap), "#F2F2F2")
    d = ImageDraw.Draw(canvas)
    font = ImageFont.truetype(FONT_B, 24)
    x = gap
    for im, label in pages:
        canvas.paste(im, (x, top))
        d.rectangle([x - 1, top - 1, x + im.width, top + im.height], outline="#999999")
        tw = d.textlength(label, font=font)
        d.text((x + (im.width - tw) / 2, 12), label, font=font, fill="#1F4E78")
        x += im.width + gap
    out = ROOT / "docs" / "preview_input.png"
    canvas.save(out)
    print("saved", out)


if __name__ == "__main__":
    main()
