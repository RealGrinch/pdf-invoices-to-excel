# PDF invoices and scans to Excel

[Русский](README.md) · **English**

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![CI](https://github.com/TonyGrey13/pdf-invoices-to-excel/actions/workflows/ci.yml/badge.svg)](https://github.com/TonyGrey13/pdf-invoices-to-excel/actions/workflows/ci.yml)

Convert PDF invoices, price lists and scanned documents into a formatted Excel workbook and check the totals. Runs locally without OpenAI.

Demo project with sample data. I can adapt it to your workflow.

![Summary sheet in Excel](docs/preview_summary.png)

## Who it is for

For accounting, procurement, and anyone who processes source documents: a folder of invoices, price lists and scans becomes one Excel file with line items, totals and a list of mismatches. Sample files are in `samples/`.

## Features

- Reads PDF, PNG, JPG, JPEG, TIFF, BMP and WEBP from a folder, or a single file.
- Extracts text and tables with [MinerU](https://github.com/opendatalab/MinerU) (locally, with OCR for scans) or with pdfplumber for PDFs that already have a text layer.
- Detects document type, number, date, supplier and buyer, including tax IDs (INN).
- Parses line items: number, code/SKU, name, quantity, unit, price, amount.
- Checks quantity × price, line-item sum against the document total, subtotal + VAT against the amount due, and that number, date and supplier are present.
- Writes `invoices.xlsx` (Summary, All items, one sheet per document, Problems) and a `problems.log` journal.
- Reads amounts such as `1 234,56` and dates such as `12.11.2026` or `12 ноября 2026 г.`.
- Caches MinerU output so a repeat run of the same folder does not parse the files again.

## Quick start

Python 3.11 or newer is required.

```bash
git clone https://github.com/TonyGrey13/pdf-invoices-to-excel.git
cd pdf-invoices-to-excel
python -m venv .venv
```

Linux / macOS:

```bash
source .venv/bin/activate
```

Windows:

```bash
.venv\Scripts\activate
```

Install runtime dependencies and run:

```bash
pip install -e .
python -m pdf_invoices_to_excel samples -o samples/output
```

Without MinerU, only PDFs with a text layer are processed. For scans and photos:

```bash
pip install -r requirements-mineru.txt
mineru-kit models download --tier standard
```

On the first run MinerU may download its models. After that, recognition does not need the internet.

### Development and tests

```bash
pip install -e ".[dev]"
ruff check .
ruff format --check .
pytest
```

## Example

Input is a folder of documents:

![Sample input documents](docs/preview_input.png)

Command:

```bash
python -m pdf_invoices_to_excel samples -o samples/output
```

Output is `invoices.xlsx` and `problems.log`. The All items sheet collects every line from every document, with a grand total at the bottom:

![All items sheet](docs/preview_combined.png)

Each document can have its own sheet with the header, line items, totals and the check result:

![Invoice 147 sheet](docs/preview_invoice_147.png)

If there are no findings, the Problems sheet says «Проблем не найдено»:

![Problems sheet with no findings](docs/preview_problems.png)

If an invoice has a wrong amount (the line was changed for this example):

![Example Problems sheet](docs/preview_problems_example.png)

```text
[ошибка] schet_147_oshibka_v_summe.pdf: строка 2: «Картридж лазерный черный, совместимый»: количество × цена = 7 350,00, а в графе «Сумма» 7 000,00
[ошибка] schet_147_oshibka_v_summe.pdf: сумма строк 21 454,50 не совпадает с итогом документа 21 804,50 (разница -350,00)
```

Result of a run on the samples in `samples/output/`:

| File | Type | Number | Date | Supplier | Items | Line sum | Total | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| price_list_kanctorg.pdf | Price list | 3 | 01.12.2026 | ООО «КанцТорг-Пример» | 12 | — | — | ок |
| schet_147_severny_sklad.pdf | Payment invoice | 147 | 12.11.2026 | ООО «Северный Склад» | 6 | 21 804,50 | 21 804,50 | ок |
| schet_58_lavka_bumagi_scan.png | Payment invoice | 58 | 25.11.2026 | ООО «Лавка Бумаги» | 5 | 15 905,00 | 15 905,00 | ок |

Useful variants:

```bash
python -m pdf_invoices_to_excel samples -o output --engine mineru
python -m pdf_invoices_to_excel samples -o output --engine pdfplumber
python -m pdf_invoices_to_excel samples -o output --config config.example.yaml
python -m pdf_invoices_to_excel --help
```

Exit code: `0` — no errors, `1` — validation errors or unreadable files, `2` — missing input path or invalid settings.

## Configuration

Pass a YAML file with `--config`. See `config.example.yaml`.

| Setting | Default | Meaning |
| --- | --- | --- |
| `engine` | `auto` | `auto` — MinerU if installed, otherwise pdfplumber; `mineru`; `pdfplumber` |
| `mineru_tier` | `standard` | MinerU tier: `standard`, `basic`, `flash`. Russian scans need `standard` |
| `tolerance` | `0.01` | Allowed amount difference |
| `per_document_sheets` | `true` | One Excel sheet per document |
| `cache_dir` | `.cache/mineru` | MinerU cache; an empty string disables the cache |

The same values can be set with `--engine`, `--tier` and `--no-cache`. The `INVOICES_ENGINE` environment variable overrides `engine`.

`basic` and `flash` are faster, but MinerU 4.5 OCR has no Cyrillic. For PDFs with a text layer, those tiers and pdfplumber both work.

## MinerU license

This project's code is MIT, see [LICENSE](LICENSE). MinerU is not bundled and is installed separately. MinerU is distributed under the [MinerU Open Source License](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md): Apache 2.0 with additional terms. Commercial use is allowed (a separate license is required only above 100 million monthly active users or monthly revenue above USD 20 million). If you provide an online service to third parties based on MinerU, you must clearly indicate that MinerU is used.

## Contacts

**Anton Rogachev (Grinch)** · Hire me: [Telegram @The_RealGrinch](https://t.me/The_RealGrinch) · [Email](mailto:antoxa.rogachev@gmail.com)
