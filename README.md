# Счета, прайс-листы и сканы в Excel

**Русский** · [English](README.en.md)

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![CI](https://github.com/RealGrinch/pdf-invoices-to-excel/actions/workflows/ci.yml/badge.svg)](https://github.com/RealGrinch/pdf-invoices-to-excel/actions/workflows/ci.yml)

Программа переносит PDF-счета, прайс-листы и сканы документов в оформленную книгу Excel и проверяет итоги. Работает локально, без OpenAI.

Демонстрационный проект на тестовых данных. Адаптирую под ваши задачи.

![Лист «Сводка» в Excel](docs/preview_summary.png)

## Для кого

Для бухгалтерии, закупок и разбора первички: папка со счетами, прайсами и сканами превращается в один файл Excel с позициями, итогами и списком расхождений. Образцы лежат в `samples/`.

## Возможности

- Берёт PDF, PNG, JPG, JPEG, TIFF, BMP и WEBP из указанной папки или один файл.
- Извлекает текст и таблицы через [MinerU](https://github.com/opendatalab/MinerU) (локально, с OCR для сканов) или через pdfplumber для PDF с текстовым слоем.
- Определяет тип документа, номер, дату, поставщика и покупателя с ИНН.
- Разбирает позиции: №, код/артикул, наименование, количество, единица, цена, сумма.
- Проверяет количество × цену, сумму строк против итога, «Итого» + НДС против «Всего к оплате», а также номер, дату и поставщика.
- Пишет `invoices.xlsx` (листы «Сводка», «Все позиции», лист на документ, «Проблемы») и журнал `problems.log`.
- Читает числа вида «1 234,56» и даты «12.11.2026» / «12 ноября 2026 г.».
- Кэширует результат MinerU, чтобы повторный запуск той же папки не разбирал файлы заново.

## Быстрый старт

Нужен Python 3.11 или новее.

```bash
git clone https://github.com/RealGrinch/pdf-invoices-to-excel.git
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

Установка рабочих зависимостей и запуск:

```bash
pip install -e .
python -m pdf_invoices_to_excel samples -o samples/output
```

Без MinerU обрабатываются только PDF с текстовым слоем. Для сканов и фото:

```bash
pip install -r requirements-mineru.txt
mineru-kit models download --tier standard
```

При первом запуске MinerU может сам скачать модели. После этого интернет для распознавания не нужен.

### Разработка и тесты

```bash
pip install -e ".[dev]"
ruff check .
ruff format --check .
pytest
```

## Пример

На вход — папка с документами:

![Входные образцы](docs/preview_input.png)

Команда:

```bash
python -m pdf_invoices_to_excel samples -o samples/output
```

На выходе — `invoices.xlsx` и `problems.log`. Лист «Все позиции» собирает строки всех документов, внизу общий итог:

![Лист «Все позиции»](docs/preview_combined.png)

Отдельный лист на каждый документ — шапка, позиции, итоги и результат проверки:

![Лист счёта № 147](docs/preview_invoice_147.png)

Если замечаний нет, на листе «Проблемы» написано «Проблем не найдено»:

![Лист «Проблемы» без замечаний](docs/preview_problems.png)

Если в счёте ошибка в сумме (строка изменена для примера):

![Пример листа «Проблемы»](docs/preview_problems_example.png)

```text
[ошибка] schet_147_oshibka_v_summe.pdf: строка 2: «Картридж лазерный черный, совместимый»: количество × цена = 7 350,00, а в графе «Сумма» 7 000,00
[ошибка] schet_147_oshibka_v_summe.pdf: сумма строк 21 454,50 не совпадает с итогом документа 21 804,50 (разница -350,00)
```

Результат запуска на образцах из `samples/output/`:

| Файл | Тип | Номер | Дата | Поставщик | Позиций | Сумма строк | Итого | Статус |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| price_list_kanctorg.pdf | Прайс-лист | 3 | 01.12.2026 | ООО «КанцТорг-Пример» | 12 | — | — | ок |
| schet_147_severny_sklad.pdf | Счёт на оплату | 147 | 12.11.2026 | ООО «Северный Склад» | 6 | 21 804,50 | 21 804,50 | ок |
| schet_58_lavka_bumagi_scan.png | Счёт на оплату | 58 | 25.11.2026 | ООО «Лавка Бумаги» | 5 | 15 905,00 | 15 905,00 | ок |

Полезные варианты:

```bash
python -m pdf_invoices_to_excel samples -o output --engine mineru
python -m pdf_invoices_to_excel samples -o output --engine pdfplumber
python -m pdf_invoices_to_excel samples -o output --config config.example.yaml
python -m pdf_invoices_to_excel --help
```

Код возврата: `0` — ошибок нет, `1` — есть ошибки проверки или нечитаемые файлы, `2` — нет входного пути или ошибка настроек.

## Настройки

Файл YAML передаётся через `--config`. Пример — `config.example.yaml`.

| Параметр | По умолчанию | Смысл |
| --- | --- | --- |
| `engine` | `auto` | `auto` — MinerU, если установлен, иначе pdfplumber; `mineru`; `pdfplumber` |
| `mineru_tier` | `standard` | Уровень MinerU: `standard`, `basic`, `flash`. Для русских сканов нужен `standard` |
| `tolerance` | `0.01` | Допустимое расхождение сумм |
| `per_document_sheets` | `true` | Отдельный лист Excel на каждый документ |
| `cache_dir` | `.cache/mineru` | Кэш MinerU; пустая строка отключает кэш |

Те же значения можно задать флагами `--engine`, `--tier` и `--no-cache`. Переменная окружения `INVOICES_ENGINE` переопределяет `engine`.

Уровни `basic` и `flash` быстрее, но OCR MinerU 4.5 не содержит кириллицы. Для PDF с текстовым слоем подходят они и pdfplumber.

## Лицензия MinerU

Код этого проекта — MIT, см. [LICENSE](LICENSE). MinerU в репозиторий не входит и ставится отдельно. MinerU распространяется под [MinerU Open Source License](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md): это Apache 2.0 с дополнительными условиями. Коммерческое использование разрешено (отдельная лицензия нужна только при более чем 100 млн активных пользователей в месяц или выручке свыше 20 млн долларов в месяц). Если на основе MinerU третьим лицам предоставляется онлайн-сервис, нужно заметно указать, что используется MinerU.

## Контакты

**Антон Рогачев (Grinch)** · Заказать: [Telegram @The_RealGrinch](https://t.me/The_RealGrinch) · [Почта](mailto:antoxa.rogachev@gmail.com)
