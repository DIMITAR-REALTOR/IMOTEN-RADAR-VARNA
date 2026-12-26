# Изолиран live тест на OLX.bg и imot.bg

- Task ID: IRV-20261226-LIVE-OLX-IMOT
- Заявена идентичност на агент/инструмент: ChatGPT чрез GitHub connector
- Начало (UTC): 2026-12-26T22:32:00Z
- Край (UTC): IN PROGRESS — workflow run е активен
- Repository: DIMITAR-REALTOR/IMOTEN-RADAR-VARNA
- Branch: `fix/alo-new-listing-layout`
- Начален commit: `9853531cea096f69973f5bbdbda39727548fd391`
- Текущ commit при последната проверка: `32b741273c57e0efb0825064b82ac82dd9a28837` (документационен commit след стартирането на run-а)
- Междинни commits: `b2116b2ab027efb3d70e73f157fc6173971d1b01` (начален отчет), `b8c38d8a0bc6668cee2e1bd5b908f64d545a3c9c` (workflow), `f355fa6e12e7d02b6b3b55ec967abbc162751377` (еднократен push trigger)
- PR: #9 — https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/pull/9 (Open/Draft, not merged)
- Main при старта и последната проверка: `0974da6ecd3ca19457cffebac9897fd670758f14` (не е променян)
- Live workflow run: [52018934107](https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/actions/runs/52018934107)

## Задача и бизнес цел

Добавяне и изпълнение на отделна ограничена live проверка за OLX.bg и imot.bg спрямо реалните резултатни страници и обяви, без задействане на производствения поток.

## Първоначално състояние и ограничения

- Прочетени: `AGENTS.md`, `CONTEXT.md`, `README.md`, `scraper.py`, `scraper_safety.py`, съществуващите workflow-и и предходните записи в `docs/agents/ACTIVITY_LOG.md`.
- `docs/agents/REPORT_TEMPLATE.md` не съществува (GitHub API 404); използвана е задължителната структура от `AGENTS.md`.
- Съществуващият `.github/workflows/scraper.yml` включва merge/publish/archive/sync jobs и не е стартиран.
- Scraper `SCRAPE_STAGING_ONLY=1` записва временен CSV и диагностичен report и излиза преди production CSV, history, снимки и dashboard.
- OLX private pass може да се ограничи до една страница за продажба и една за наем; `OLX_FETCH_PHONES=0`.
- imot.bg може да се ограничи до една страница за всеки pass; `IMOT_FETCH_FULL_DESC=0` предотвратява detail-page обход. `fe_agkinds` seller филтрите изискват успешен login.
- PR #9 е Open/Draft; main не се променя.

## Реализиран обхват

Създаден е `.github/workflows/olx-imot-isolated-live-validation.yml` със:
1. Два независими job-а — OLX.bg и imot.bg.
2. Единствен първоначален автоматичен trigger — push към одобрения branch при промяна на този workflow; наличен е и `workflow_dispatch` за бъдеща употреба, когато workflow файлът е в default branch.
3. OLX: само private pass; една страница за продажба и една за наем; изключено извличане на телефони.
4. imot.bg: една страница за всеки pass; изисква вече съществуващите secrets `IMOT_EMAIL` и `IMOT_PASSWORD`; detail pages и телефонно извличане не се включват.
5. И двата job-а използват `SCRAPE_STAGING_ONLY=1`, отделни временни output/report/checkpoint пътища, `MIN_LISTINGS=1` и не стартират merge/build/archive/publish/history/REMI sync.
6. CSV и checkpoint файловете не се качват като artifacts. Качва се само агрегирано резюме без обяви, URL-и, описания, телефони или credentials.
7. Добавени са проверки за нулеви резултати, source errors, parse errors/timeouts, OLX seller labels и наличие на трите imot.bg `fe_agkinds` pass-а.

## Променени файлове

- `.github/workflows/olx-imot-isolated-live-validation.yml` — нов изолиран workflow.
- `docs/agents/reports/20261226-223200-olx-imot-isolated-live-validation.md` — този отчет.
- `docs/agents/ACTIVITY_LOG.md` — append-only записът се добавя след тази актуализация.

## Проверки и текущи резултати

- Статичен преглед на workflow/script пътя: извършен; потвърден staging-only изход преди production CSV/history/photo/dashboard операции.
- GitHub Actions разпознава новия workflow и стартира run `52018934107` с event `push`, head `f355fa6e12e7d02b6b3b55ec967abbc162751377`.
- Последна проверка на jobs: OLX job `160838466016` — `in_progress` (инсталира dependencies/Chromium); imot.bg job `160838465619` — `in_progress` (инсталира dependencies/Chromium).
- OLX live validation: IN PROGRESS; резултатите още не са налични.
- imot.bg live validation: QUEUED; резултатите още не са налични.
- Unit tests за новия workflow: NOT RUN отделно; GitHub Actions ще валидира YAML/steps при изпълнение. Съществуващият ALO unit-test workflow е отделен.
- Production scrape / merge / publish / archive / REMI sync: NOT RUN; извън обхвата.

## Рискове и неизвестни

- Достъпът до сайтовете може да бъде отказан или да покаже CAPTCHA/anti-bot защита; workflow не заобикаля такива ограничения.
- Ако imot.bg login secrets липсват или login не успее, job-ът няма да потвърди трите `fe_agkinds` pass-а и ще се отчете като неуспешен.
- Една страница на pass е извадкова проверка, не пълен обход на всички категории.
- Текущият imot.bg report няма отделен брояч за изключени банки/ЧСИ; workflow изрично отбелязва това като неподлежащо на количествено потвърждение от наличния report, без да измисля брой.
- Наличният GitHub connector няма workflow-dispatch операция; първоначалният run е стартиран чрез ограничен push trigger към същия branch.

## Странични ефекти и безопасност

- Не са променяни `main`, production workflow, production CSV, history, снимки, dashboard, REMI код или данни.
- Не са извършвани merge, archive, publish или sync.
- Не са качвани CSV, checkpoints, listing URLs, описания, телефони, credentials или cookies.
- Използват се само вече съществуващите GitHub Secrets за imot.bg login; secrets не са променяни.

## Финален статус

IN PROGRESS — workflow е създаден и стартиран; двата live job-а трябва да приключат преди финален извод.
