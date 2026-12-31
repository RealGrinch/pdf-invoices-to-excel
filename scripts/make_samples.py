"""Генерация вымышленных образцов: 2 текстовых PDF и 1 «скан» в PNG.

Все организации, ИНН и реквизиты вымышлены и приведены только для демонстрации.
Запуск: python scripts/make_samples.py
"""

from __future__ import annotations

import random
from decimal import Decimal
from pathlib import Path

from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")

pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))


def money(v: Decimal) -> str:
    s = f"{v:,.2f}"
    return s.replace(",", " ").replace(".", ",")


def qty(v: Decimal) -> str:
    return f"{v.normalize():f}".replace(".", ",")


def draw_bank_header(
    c: canvas.Canvas, bank: str, bik: str, corr: str, inn: str, kpp: str, name: str, acc: str
) -> float:
    w, h = A4
    top = h - 15 * mm
    data = [
        [bank, "", "БИК", bik],
        ["Банк получателя", "", "Сч. №", corr],
        [f"ИНН {inn}", f"КПП {kpp}", "Сч. №", acc],
        [name, "", "", ""],
        ["Получатель", "", "", ""],
    ]
    t = Table(
        data,
        colWidths=[55 * mm, 40 * mm, 15 * mm, 70 * mm],
        rowHeights=[6 * mm, 5 * mm, 6 * mm, 6 * mm, 5 * mm],
    )
    t.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "DejaVu"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("SPAN", (0, 0), (1, 0)),
                ("SPAN", (0, 1), (1, 1)),
                ("SPAN", (0, 3), (1, 3)),
                ("SPAN", (0, 4), (1, 4)),
                ("SPAN", (3, 2), (3, 4)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTSIZE", (0, 1), (1, 1), 6),
                ("FONTSIZE", (0, 4), (1, 4), 6),
            ]
        )
    )
    tw, th = t.wrap(0, 0)
    t.drawOn(c, 15 * mm, top - th)
    return top - th


def draw_invoice(
    path: Path,
    *,
    number: str,
    date_text: str,
    supplier: dict,
    buyer: str,
    items: list,
    vat_rate: int | None,
    basis: str = "",
) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    y = draw_bank_header(
        c,
        supplier["bank"],
        supplier["bik"],
        supplier["corr"],
        supplier["inn"],
        supplier["kpp"],
        supplier["name"],
        supplier["acc"],
    )
    y -= 14 * mm
    c.setFont("DejaVu-Bold", 14)
    c.drawString(15 * mm, y, f"Счет на оплату № {number} от {date_text}")
    y -= 3 * mm
    c.setLineWidth(1.2)
    c.line(15 * mm, y, w - 15 * mm, y)
    y -= 8 * mm
    c.setFont("DejaVu", 9)
    c.drawString(15 * mm, y, "Поставщик")
    c.setFont("DejaVu-Bold", 9)
    c.drawString(
        38 * mm, y, f"{supplier['name']}, ИНН {supplier['inn']}, КПП {supplier['kpp']}, {supplier['addr']}"
    )
    y -= 7 * mm
    c.setFont("DejaVu", 9)
    c.drawString(15 * mm, y, "Покупатель")
    c.setFont("DejaVu-Bold", 9)
    c.drawString(38 * mm, y, buyer)
    if basis:
        y -= 7 * mm
        c.setFont("DejaVu", 9)
        c.drawString(15 * mm, y, "Основание")
        c.drawString(38 * mm, y, basis)
    y -= 8 * mm

    rows = [["№", "Код", "Товары (работы, услуги)", "Кол-во", "Ед.", "Цена", "Сумма"]]
    total = Decimal("0")
    for i, (code, name, q, unit, price) in enumerate(items, start=1):
        amount = (Decimal(q) * Decimal(price)).quantize(Decimal("0.01"))
        total += amount
        rows.append([str(i), code, name, qty(Decimal(q)), unit, money(Decimal(price)), money(amount)])
    t = Table(rows, colWidths=[8 * mm, 18 * mm, 84 * mm, 15 * mm, 12 * mm, 21 * mm, 22 * mm])
    t.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), "DejaVu-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "DejaVu"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
                ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),
            ]
        )
    )
    tw, th = t.wrap(0, 0)
    y -= th
    t.drawOn(c, 15 * mm, y)

    y -= 8 * mm
    c.setFont("DejaVu-Bold", 9)
    c.drawRightString(w - 40 * mm, y, "Итого:")
    c.drawRightString(w - 15 * mm, y, money(total))
    y -= 5 * mm
    if vat_rate:
        vat = (total * vat_rate / (100 + vat_rate)).quantize(Decimal("0.01"))
        c.drawRightString(w - 40 * mm, y, f"В том числе НДС {vat_rate}%:")
        c.drawRightString(w - 15 * mm, y, money(vat))
    else:
        c.drawRightString(w - 40 * mm, y, "Без налога (НДС):")
        c.drawRightString(w - 15 * mm, y, "-")
    y -= 5 * mm
    c.drawRightString(w - 40 * mm, y, "Всего к оплате:")
    c.drawRightString(w - 15 * mm, y, money(total))
    y -= 9 * mm
    c.setFont("DejaVu", 9)
    c.drawString(15 * mm, y, f"Всего наименований {len(items)}, на сумму {money(total)} руб.")
    y -= 10 * mm
    c.line(15 * mm, y, w - 15 * mm, y)
    y -= 12 * mm
    c.drawString(15 * mm, y, "Руководитель ______________________")
    c.drawString(110 * mm, y, "Бухгалтер ______________________")
    c.setFont("DejaVu", 6)
    c.setFillColor(colors.grey)
    c.drawString(15 * mm, 10 * mm, "Демонстрационный образец. Все организации, ИНН и реквизиты вымышлены.")
    c.save()


def draw_price_list(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    y = h - 20 * mm
    c.setFont("DejaVu-Bold", 12)
    c.drawCentredString(w / 2, y, "ООО «КанцТорг-Пример»")
    y -= 6 * mm
    c.setFont("DejaVu", 9)
    c.drawCentredString(w / 2, y, "ИНН 5000000004, г. Примерный, ул. Складская, д. 7")
    y -= 12 * mm
    c.setFont("DejaVu-Bold", 14)
    c.drawCentredString(w / 2, y, "Прайс-лист № 3 от 01 декабря 2026 г.")
    y -= 6 * mm
    c.setFont("DejaVu", 9)
    c.drawCentredString(w / 2, y, "Цены указаны в рублях с НДС 20%")
    y -= 8 * mm
    items = [
        ("KT-0012", "Ручка шариковая синяя, 0,7 мм", "шт", "18.50"),
        ("KT-0013", "Ручка гелевая черная, 0,5 мм", "шт", "32.00"),
        ("KT-0101", "Карандаш чернографитный HB с ластиком", "шт", "14.90"),
        ("KT-0210", "Тетрадь 48 л., клетка, обложка картон", "шт", "46.00"),
        ("KT-0211", "Тетрадь 96 л., клетка, на гребне", "шт", "112.00"),
        ("KT-0305", "Папка-регистратор 75 мм, синяя", "шт", "189.00"),
        ("KT-0306", "Папка-уголок А4, прозрачная", "шт", "11.20"),
        ("KT-0410", "Степлер № 24/6 до 25 листов", "шт", "265.00"),
        ("KT-0411", "Скобы для степлера № 24/6, 1000 шт", "уп", "38.00"),
        ("KT-0520", "Бумага офисная А4, 80 г/м², 500 л.", "пач", "412.00"),
        ("KT-0601", "Маркер-выделитель текста, желтый", "шт", "54.00"),
        ("KT-0710", "Клей-карандаш 21 г", "шт", "67.50"),
    ]
    rows = [["№", "Артикул", "Наименование", "Ед.", "Цена"]]
    for i, (code, name, unit, price) in enumerate(items, start=1):
        rows.append([str(i), code, name, unit, money(Decimal(price))])
    t = Table(rows, colWidths=[10 * mm, 22 * mm, 110 * mm, 15 * mm, 23 * mm])
    t.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), "DejaVu-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "DejaVu"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("ALIGN", (4, 1), (4, -1), "RIGHT"),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),
            ]
        )
    )
    tw, th = t.wrap(0, 0)
    y -= th
    t.drawOn(c, 15 * mm, y)
    c.setFont("DejaVu", 6)
    c.setFillColor(colors.grey)
    c.drawString(15 * mm, 10 * mm, "Демонстрационный образец. Все организации, ИНН и реквизиты вымышлены.")
    c.save()


def make_scan(pdf: Path, png: Path, angle: float = 1.4) -> None:
    """PDF -> PNG 150 dpi с лёгким поворотом, шумом, размытием и серым фоном, как у скана."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf))
    img = doc[0].render(scale=150 / 72).to_pil().convert("L")
    img = img.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=235)
    rnd = random.Random(42)
    noise = Image.effect_noise(img.size, 18).convert("L")
    img = Image.blend(img, noise, 0.12)
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    img = img.point(lambda p: min(255, int(p * 0.96) + 6))
    # Небольшая тень у края, как при сканировании
    px = img.load()
    for x in range(img.width):
        for yy in range(6):
            px[x, yy] = max(0, px[x, yy] - (6 - yy) * 8)
    _ = rnd
    img.save(png, dpi=(150, 150))


def main() -> None:
    SAMPLES.mkdir(exist_ok=True)
    sever = dict(
        bank="АО «Пример-Банк»",
        bik="044500000",
        corr="30101810000000000000",
        inn="7700000001",
        kpp="770001001",
        name="ООО «Северный Склад»",
        acc="40702810000000000001",
        addr="127000, г. Примерный, ул. Складская, д. 1",
    )
    lavka = dict(
        bank="ПАО «Демо-Банк»",
        bik="044500001",
        corr="30101810000000000001",
        inn="7800000002",
        kpp="780001001",
        name="ООО «Лавка Бумаги»",
        acc="40702810000000000002",
        addr="190000, г. Образцовый, пр. Бумажный, д. 5",
    )
    draw_invoice(
        SAMPLES / "schet_147_severny_sklad.pdf",
        number="147",
        date_text="12 ноября 2026 г.",
        supplier=sever,
        buyer="ООО «Ромашка Плюс», ИНН 7700000003, КПП 770001001, 125000, г. Примерный, ул. Цветочная, д. 3",
        basis="Договор поставки № 12/2026 от 01.10.2026",
        items=[
            ("СС-1001", "Бумага офисная А4, 80 г/м², 500 л.", "20", "пач", "389.00"),
            ("СС-1015", "Картридж лазерный черный, совместимый", "3", "шт", "2450.00"),
            ("СС-2030", "Папка-регистратор 50 мм, черная", "15", "шт", "165.50"),
            ("СС-3102", "Скотч упаковочный 48 мм × 66 м", "24", "шт", "78.00"),
            ("СС-4420", "Короб архивный 325×235×180 мм", "10", "шт", "142.00"),
            ("СС-5001", "Доставка по городу", "1", "усл", "900.00"),
        ],
        vat_rate=20,
    )
    draw_price_list(SAMPLES / "price_list_kanctorg.pdf")
    tmp_pdf = SAMPLES / "_lavka_source.pdf"
    draw_invoice(
        tmp_pdf,
        number="58",
        date_text="25.11.2026",
        supplier=lavka,
        buyer="ИП Примеров П. П., ИНН 500000000005",
        items=[
            ("ЛБ-010", "Бумага для флипчарта 67,5×98 см, 20 л.", "5", "уп", "540.00"),
            ("ЛБ-022", "Блокнот А5 на пружине, 80 л.", "30", "шт", "96.00"),
            ("ЛБ-037", "Конверт почтовый C4, 229×324 мм", "200", "шт", "9.40"),
            ("ЛБ-041", "Ежедневник датированный 2027, А5", "12", "шт", "615.00"),
            ("ЛБ-055", "Пакет крафт с ручками 240×140×280 мм", "50", "шт", "21.30"),
        ],
        vat_rate=None,
    )
    make_scan(tmp_pdf, SAMPLES / "schet_58_lavka_bumagi_scan.png")
    tmp_pdf.unlink()
    print("Образцы записаны в", SAMPLES)


if __name__ == "__main__":
    main()
