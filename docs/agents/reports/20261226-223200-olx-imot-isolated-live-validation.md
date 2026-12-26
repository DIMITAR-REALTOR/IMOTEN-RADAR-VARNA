# Изолиран live тест на OLX.bg и imot.bg

- Task ID: IRV-20261226-LIVE-OLX-IMOT
- Заявена идентичност на агент/инструмент: ChatGPT чрез GitHub connector
- Начало (UTC): 2026-12-26T22:32:00Z
- Край (UTC): IN PROGRESS
- Repository: DIMITAR-REALTOR/IMOTEN-RADAR-VARNA
- Branch: `fix/alo-new-listing-layout`
- Начален commit: `9853531cea096f69973f5bbdbda39727548fd391`
- PR: #9 — https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/pull/9
- Main при старта: `0974da6ecd3ca19457cffebac9897fd670758f14`

## Задача и бизнес цел

Да се добави отделен ръчно стартиран GitHub Actions workflow за реални, ограничени проверки на OLX.bg и imot.bg. Целта е да се провери текущото поведение на парсерите спрямо live резултатните страници и реалните обяви, без да се задейства производственият поток.

## Първоначално състояние и ограничения

- Прочетени: `AGENTS.md`, `CONTEXT.md`, `README.md`, `scraper.py`, `scraper_safety.py`, съществуващите workflow-и и предходните записи в `docs/agents/ACTIVITY_LOG.md`.
- `docs/agents/REPORT_TEMPLATE.md` не съществува (GitHub API 404); използва се задължителната структура от `AGENTS.md`.
- Съществуващият `.github/workflows/scraper.yml` включва последващи merge/publish/archive/sync jobs и не е подходящ за live тест.
- Съществуващият scraper поддържа `SCRAPE_STAGING_ONLY=1`: записва само временен staging CSV и диагностичен report, след което излиза преди production CSV, history, снимки и dashboard.
- OLX има отделен private pass; телефонното извличане може да бъде изключено с `OLX_FETCH_PHONES=0`.
- imot.bg извлича от резултатните страници; `IMOT_FETCH_FULL_DESC=0` предотвратява detail-page обход. Филтрите `fe_agkinds` за частни лица и строители/инвеститори се изпълняват само при успешен login.
- Началният commit/branch и PR #9 са проверени през GitHub API. PR #9 е Open/Draft; main не се променя.
- Разрешен обхват: нов изолиран workflow и неговите отчети. Забранени странични ефекти: production CSV/history/photos/dashboard, архивиране, merge, publish, REMI sync и промяна на production workflow.

## Планиран обхват

1. Нов workflow само с `workflow_dispatch`, без push/PR/cron trigger.
2. Два независими job-а: OLX.bg и imot.bg, по една резултатна страница на pass.
3. Използване на `SCRAPE_STAGING_ONLY=1`, временни пътища в runner workspace, без качване на CSV/checkpoint-и.
4. OLX: само private pass, `OLX_FETCH_PHONES=0`.
5. imot.bg: login чрез вече конфигуриран GitHub Secret, ако е наличен; `IMOT_FETCH_FULL_DESC=0`; без detail-page извличане.
6. Артефактът съдържа само агрегирани броячи и статуса на pass-овете — без обяви, URL адреси, описания, телефони, credentials или cookies.
7. Добавяне на този отчет и append-only запис в Activity Log.

## Проверки и резултати

- Статичен преглед на workflow/script пътя: IMPLEMENTED? NOT YET.
- Нов изолиран workflow: PLANNED.
- Unit tests: NOT RUN.
- OLX live validation: NOT RUN — workflow още не е създаден/стартиран.
- imot.bg live validation: NOT RUN — workflow още не е създаден/стартиран.
- Production scrape / merge / publish / archive / REMI sync: NOT RUN; извън обхвата.

## Рискове и неизвестни

- Достъпът до imot.bg може да бъде отказан или да покаже CAPTCHA/anti-bot защита; workflow не трябва да я заобикаля.
- Ако GitHub Secrets `IMOT_EMAIL` / `IMOT_PASSWORD` липсват или login не успее, потвърждение на `fe_agkinds` seller филтрите няма да има.
- Ограничението до една страница на pass означава извадкова проверка, не пълен обход или доказателство за всички категории.
- Наличният GitHub connector не предоставя workflow-dispatch операция; след подготовката потребителят ще трябва да стартира workflow от GitHub Actions UI.

## Променени файлове

Засега е създаден само този начален отчет. Реалните промени и резултати ще се добавят след изпълнението.

## Финален статус

IN PROGRESS
