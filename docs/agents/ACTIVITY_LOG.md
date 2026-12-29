# Activity Log — IMOTEN-RADAR-VARNA

## 2026-12-29 — Подобрения на статистиките и сигналите в радара

- Доклад: `docs/agents/reports/20261229-radar-insights-quality.md`.
- Променени файлове: `scripts/radar_shell.html`, `scripts/build_radar.py`, `tests/test_build_radar_history.py`.
- Историческа графика: използва запазените месечни snapshot цени, а не текущата цена по месец на първо засичане.
- Генераторът пази последните 6 месеца месечни стойности; добавен е тест за шестмесечния прозорец.
- Добавен е прозрачен рейтинг за възможности: собственик, спешност, сравнима цена, намаление поне 3% и престой.
- Сравнение на цена се показва само при минимум 5 сходни активни обяви (същия квартал, тип/стаи и вид сделка; площ ±20%).
- Долната таблица с обяви, снимки, колони, сортиране и пагинация не е променяна.
- Не са изпълнявани scrape/import или промени в Supabase.
- Тестовете не са изпълнени локално; CI трябва да бъде проверен през PR.
- Клон: `feat/radar-insights-quality`; няма промени в `main`.

## 2026-12-19 — Технически план: Корекция на scraper и импорт към REMI

- Доклад: docs/agents/reports/20261219-170000-scraper-import-correction-plan.md
- Основа: docs/agents/reports/20261219-170000-scraper-seller-type-audit.md
- Обхват: Уеднаквяване на CSV схемата, запазване на полета при sync, съвместимост със стари CSV-и, защита от загуба, обработка на 45 непълни OLX записи, установяване произхода на 11 fakti_bg записи, възстановяване на исторически данни.
- Ограничения: без промени в код, CSV, Supabase, без scraping/import, без commit/push.
- Следваща стъпка: очаква се отделно одобрение за реализация.
"

## 2026-12-19 — Етап 2: Нормализация на CSV схема и запазване на Тип_продавач

- Променени файлове: `scraper_safety.py` (Етап 1 валидация), `scripts/sync_to_remi.py`.
- Добавена функция `normalize_row_columns()` в sync_to_remi.py — гарантира, че всички `FINAL_COLUMNS` присъстват (празна стойност при липса).
- Приложена в `collect_history()`, `main()` (current rows) и `collect_checkpoint_rows()`.
- `merge_nonempty_rows()` вече третира празен/"unknown" `Тип_продавач` като липсващ, така че известна стойност (private/agency) не се изтрива.
- Вградено seller-type-aware сливане и в collect_history inline merge.
- Добавена статистика за покритие на `Тип_продавач` с предупреждение при < 90%.
- Предупреждение в `row_to_property()` при липсващ `Тип_продавач`.
- Валидация в `validate_snapshot()` за липсваща колона и празни стойности.
- Тестове: без нови провали (3 предварително съществуващи провала остават).
- Ограничения: без commit/push, без scraping/import, без промени в live данни.

## 2026-12-19 — Етап 3: DRY-RUN backfill на seller_type

- Скрипт: `scripts/backfill_seller_type.py` (само DRY-RUN, без промени в данни).
- Тестове: `tests/test_backfill_seller_type.py` (7 теста, всички минават).
- Доклад: `docs/agents/reports/20261219-163704-seller-type-backfill-dryrun.md`.
- Детайлни резултати: `data/backfill_seller_type_dryrun.json`.
- Резултати: 34 377 уникални обяви, 788 с unknown/missing seller_type, 0 висока увереност (private/agency), 788 uncertain, 780 с липсващи данни.
- Причини: no evidence 692, insufficient evidence 92, contradictory 4.
- Ограничения: без commit/push, без scraping/import, без промени в live данни.
- Следваща стъпка: очаква се отделно одобрение за реално прилагане.
