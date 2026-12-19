# Технически план: Корекция на scraper и импорт към REMI

Дата: 19.12.2026
Режим: READ-ONLY анализ и планиране (без промени в код, CSV, Supabase)
Проект: IMOTEN-RADAR-VARNA
Основа: `docs/agents/reports/20261219-170000-scraper-seller-type-audit.md`

---

## 1. Цел

Уеднаквяване на CSV схемата, запазване на всички полета при синхронизация към REMI, съвместимост със стари CSV формати, защита от загуба на информация, обработка на непълни OLX записи, установяване произхода на fakti_bg записи и възможност за възстановяване на исторически данни.

---

## 2. Уеднаквяване на CSV схемата

### 2.1 Текущо състояние

CSV схемата се е развивала поетапно:

| Период | Липсващи колони |
|---|---|
| До 02.09.2026 (38 файла) | Тип_продавач, Тип_сделка, Ново_строителство, От_инвеститор, Снимка_локална, ID_обява, Класификация_сигурна, Неопределено |
| 03.09.2026 (1 файл) | Тип_сделка, Ново_строителство, От_инвеститор, Снимка_локална, ID_обява, Класификация_сигурна, Неопределено |
| 04.09–14.09.2026 (11 файла) | Снимка_локална, ID_обява, Класификация_сигурна, Неопределено |
| 22.09–22.11.2026 (61 файла) | ID_обяva, Класификация_сигурна, Неопределено |
| 29.11.2026+ (21 файла) | (всички колони присъстват) |

### 2.2 Предложена корекция

**Файл:** `scraper_safety.py`
**Функция:** `FINAL_COLUMNS` (ред ~20)

Добави валидация при липсващи колони в `validate_snapshot()`:

```python
def validate_snapshot(df: pd.DataFrame) -> list[str]:
    errors = []
    for col in FINAL_COLUMNS:
        if col not in df.columns:
            errors.append(f"Missing required column: {col}")
            continue
        # Check for empty seller_type
        if col == "Тип_продавач":
            empty_count = df[col].isna().sum() + (df[col] == "").sum()
            if empty_count > 0:
                errors.append(f"Empty Тип_продавач in {empty_count} rows")
    return errors
```

**Тест:** `tests/test_scraper_safety.py` — добави тест за липсваща колона и празен Тип_продавач.

### 2.3 Единообразна схема за всички исторически CSV-и

**Подход:** При sync (`sync_to_remi.py`), нормализирай редовете така че всички `FINAL_COLUMNS` присъстват (с празна стойност ако липсват).

**Файл:** `scripts/sync_to_remi.py`
**Функция:** `row_to_property()` или `collect_history()`

```python
def normalize_row_columns(row: dict, all_columns: list[str]) -> dict:
    """Ensure all expected columns exist in the row."""
    for col in all_columns:
        if col not in row:
            row[col] = ""
    return row
```

**Зависимости:** `FINAL_COLUMNS` от `scraper_safety.py`.

---

## 3. Запазване на всички полета при синхронизация към REMI

### 3.1 Текущо състояние

В `row_to_property()`:
```python
"source_metadata": {str(key): value or "" for key, value in row.items()},
```

Това вече запазва всички CSV колони в source_metadata. Проблемът е, че стари CSV-и нямат някои колони, така че ключовете отсъстват.

### 3.2 Предложена корекция

**Файл:** `scripts/sync_to_remi.py`
**Функция:** `row_to_property()`

Добави warning при липсващ `Тип_продавач`:

```python
seller_type_raw = row.get("Тип_продавач")
if seller_type_raw is None or str(seller_type_raw).strip() == "":
    logger.warning(
        "Missing Тип_продавач for listing %s (source=%s). seller_type will be 'unknown'.",
        row.get("ID_обява") or row.get("Източник"),
        source,
    )
```

**Файл:** `scripts/sync_to_remi.py`
**Функция:** `normalize_seller_type()` — не променяй. Функцията е коректна.

### 3.3 Sticky merge в REMI import endpoint

**Файл:** `src/routes/api.v1.market.import.ts` (remi-ai-bg)
**Логика:**
```typescript
seller_type:
  prop.seller_type !== "unknown"
    ? (preferIncoming(prop.seller_type, existing?.seller_type) ?? "unknown")
    : (existing?.seller_type ?? "unknown"),
```

Това е коректно — ако входящата стойност е "unknown", запазва съществуващата. Но ако съществуващата е "unknown" (защото CSV-то няма колоната), остава "unknown".

**Препоръка:** Добави лог при липсващ `Тип_продавач` в source_metadata:
```typescript
if (!prop.source_metadata?.["Тип_продавач"]) {
  console.warn(`Missing Тип_продавач for listing ${prop.source_listing_id}`);
}
```

---

## 4. Съвместимост със стари CSV формати

### 4.1 Текущо състояние

`collect_history()` в `sync_to_remi.py` вече обработва CSV-и с различни колони:
```python
daily_rows[(source, listing_id)] = {
    str(key): (value or "").strip() for key, value in row.items()
}
```

Това запазва само колоните, които присъстват в CSV-то. При merge:
```python
merged = latest_by_key.setdefault(key, {})
for field, value in row.items():
    if value:
        merged[field] = value
```

Това запазва най-новата непразна стойност. Ако поле липсва в всички CSV-и, то няма да бъде в merged.

### 4.2 Предложена корекция

Нормализирай редовете при зареждане, така че всички `FINAL_COLUMNS` присъстват:

```python
from scraper_safety import FINAL_COLUMNS

def load_csv_with_normalized_columns(path: str) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    for row in rows:
        for col in FINAL_COLUMNS:
            if col not in row:
                row[col] = ""
    return rows
```

**Зависимост:** `FINAL_COLUMNS` от `scraper_safety.py`.

---

## 5. Защита от загуба на информация при бъдещ импорт

### 5.1 Предложени мерки

1. **Валидация преди sync:** В `main()` на `sync_to_remi.py`, провери дали `Тип_продавач` е попълнен за поне 90% от редовете. Ако не — предупреди и не sync-вай.

2. **Логване:** Добави статистика в scrape_report.json:
   ```json
   {
     "seller_type_coverage": {
       "total": 4064,
       "with_type": 4064,
       "without_type": 0,
       "coverage_pct": 100.0
     }
   }
   ```

3. **CI проверка:** В `.github/workflows/scraper.yml`, добави стъпка, която проверява покритието на `Тип_продавач` преди sync.

---

## 6. Отделна обработка на 45-те непълни OLX записи

### 6.1 Текущо състояние

45 записа с source "OLX.bg" (главни букви) в REMI имат:
- Празни title, description
- Празен source_metadata
- seller_type = "unknown"

Тези записи не се scrape-ват от текущия скрейпър (който използва "olx.bg" малки букви).

### 6.2 Предложена корекция

**Подход:** Изключи тези записи от пазарен анализ. Те са артефакти от ранен импорт.

**В REMI (remi-ai-bg):**
- Добави филтър в queries, които изключват source = "OLX.bg" (главни) от статистики.
- Или: маркирай ги като "removed" с причина "incomplete_import".

**В scraper-а:**
- Не е нужно действие — скрейпърът не генерира тези записи.

**Тест:** Провери, че queries за пазарна статистика не включват OLX.bg (главни) записи.

---

## 7. Установяване произхода на 11-те "fakti_bg" записа

### 7.1 Текущо състояние

fakti.bg е само исторически източник (`HISTORICAL_SOURCE_BY_HOST` в sync_to_remi.py). Не се scrape-ва от текущия скрейпър.

### 7.2 Предложена корекция

1. **Провери произхода:** Търси в git history на scraper-а и sync скриптовете за "fakti" или "fakti.bg".

2. **Предотврати бъдещо вкарване:** В `SourceSchema` на import endpoint-а (remi-ai-bg), fakti_bg е валидна стойност. Ако не трябва да се вкарват нови fakti_bg записи, премахни я от enum-а или добави warning.

3. **В REMI:** Маркирай fakti_bg записи като "news_article" вместо "property_listing", за да не се включват в пазарна статистика.

---

## 8. Възможност за възстановяване на исторически данни

### 8.1 Подход

**Стъпка 1: Dry-run backfill скрипт**

Създай скрипт `scripts/backfill_seller_type.py`, който:
1. Чете стари CSV-и (без `Тип_продавач`).
2. Опитва се да възстанови типа от други полета:
   - OLX: търси "Частна" / "Агенция" в описанието.
   - imot.bg: търси ".seller" маркер в описанието.
   - ALO: търси ключови думи в името на подателя.
3. Генерира CSV с попълнен `Тип_продавач` за dry-run проверка.
4. **НЕ изпраща нищо към REMI** без отделно одобрение.

**Стъпка 2: Валидация на извадка**

- Възстанови типа за 50 случайни записа.
- Ръчно провери коректността.
- Ако точността е > 90%, продължи с пълен backfill.

**Стъпка 3: Прилагане (изисква одобрение)**

- Генерирай поправени CSV-и.
- Sync към REMI с `include_history=True`.
- Провери, че seller_type се обновява коректно.

### 8.2 Файлове за промяна

| Файл | Промяна |
|---|---|
| `scripts/backfill_seller_type.py` | Нов файл — backfill скрипт |
| `scripts/sync_to_remi.py` | Добави `--backfill-seller-type` флаг |
| `tests/test_backfill_seller_type.py` | Нов файл — тестове |

---

## 9. Последователност на изпълнение

### Етап 1: Валидация (без промени в live данни)

1. Добави валидация в `validate_snapshot()` (scraper_safety.py).
2. Добави warning в `row_to_property()` (sync_to_remi.py).
3. Добави тестове.
4. Провери, че текущият CSV минава валидацията.

### Етап 2: Нормализация на CSV схема (изисква одобрение)

5. Добави `normalize_row_columns()` в sync_to_remi.py.
6. Добави CI проверка за покритие на Тип_продавач.
7. Добави статистика в scrape_report.json.

### Етап 3: Backfill на исторически данни (изисква одобрение)

8. Създай `backfill_seller_type.py`.
9. Dry-run на 50 случайни записа.
10. Ръчна валидация.
11. Пълен backfill (ако точността > 90%).

### Етап 4: Очистване на непълни записи (изисква одобрение)

12. Маркирай OLX.bg (главни) записи като "removed" в REMI.
13. Маркирай fakti_bg записи като "news_article".

---

## 10. Файлове, функции, зависимости и тестове

### Файлове за промяна

| Файл | Промяна | Приоритет |
|---|---|---|
| `scraper_safety.py` | Добави валидация в `validate_snapshot()` | Висок |
| `scripts/sync_to_remi.py` | Добави warning в `row_to_property()`, `normalize_row_columns()` | Висок |
| `scripts/backfill_seller_type.py` | Нов файл | Среден |
| `tests/test_sync_to_remi.py` | Тестове за липсващ Тип_продавач | Висок |
| `tests/test_scraper_safety.py` | Тестове за валидация | Среден |
| `.github/workflows/scraper.yml` | CI проверка за покритие | Среден |

### Зависимости

- `FINAL_COLUMNS` от `scraper_safety.py` → използва се в sync_to_remi.py
- `normalize_seller_type()` от sync_to_remi.py → не променяй
- `SourceSchema` от import endpoint (remi-ai-bg) → fakti_bg валидна стойност

### Тестове

1. `test_normalize_seller_type_missing`: None/""/" " → "unknown"
2. `test_row_to_property_missing_seller_type`: ред без Тип_продавач → seller_type="unknown", source_metadata без ключа
3. `test_validate_snapshot_missing_column`: DataFrame без Тип_продавач → validation error
4. `test_validate_snapshot_empty_seller_type`: DataFrame с празен Тип_продавач → validation error
5. `test_backfill_seller_type_olx`: OLX запис с "Частна" в описанието → "private"
6. `test_backfill_seller_type_imot`: imot запис с ".seller" маркер → "agency"

---

## 11. Рискове и предпазни мерки

1. **Backfill е рисков:** Възстановяването от описание/URL може да доведе до грешки. Препоръчва се ръчна валидация на извадка.
2. **fakti_bg и OLX.bg (главни):** Не са имотни обяви. Не трябва да се включват в пазарна статистика.
3. **CSV схемата е стабилна от 29.11.2026:** Нови записи ще имат всички колони.
4. **History merge е безопасен:** `merge_nonempty_rows()` запазва съществуващи стойности.

---

## 12. Действия, изискващи отделно одобрение

1. Промени в код (scraper_safety.py, sync_to_remi.py).
2. Изпълнение на backfill скрипт.
3. Промени в REMI import endpoint (remi-ai-bg).
4. Маркиране на OLX.bg (главни) и fakti_bg записи в REMI.
5. Commit и push на промените.
"}