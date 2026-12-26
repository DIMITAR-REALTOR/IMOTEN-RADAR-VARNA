# Activity Log — IMOTEN-RADAR-VARNA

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

## 2026-12-25 — ALO new listing layout: validation and safe test-run preparation

- Доклад: `docs/agents/reports/20261225-alo-layout-validation-test-run-preparation.md`.
- PR: #9, branch `fix/alo-new-listing-layout`, reviewed head `8ea2cfe9522bb267ea0c05b1759289098d7b433e`.
- Проверени са PR diff, ALO parser, ALO unit tests, scraper safety/report logic и съществуващият scraper workflow.
- Установено: тестовият файл съдържа 10 метода (не 9); тестовете са с fake DOM; няма запазен реален ALO HTML fixture в branch.
- AGENTS.md не е намерен в нито един път в recursive tree на branch или main.
- Неизпълнени: реално изпълнение на unit тестовете, проверка с реален HTML, проверка на report counters и реален ALO тестов обход.
- Причина: наличният GitHub интерфейс позволява четене/запис на файлове, но не предоставя shell/test execution или workflow dispatch.
- Безопасност: съществуващият scraper workflow не е стартиран, защото продължава към merge/publish, запис на данни и REMI sync.
- Промени: добавен е само този доклад и записът в Activity Log; няма промени по scraper кода, workflow-ите, CSV/историята, production или REMI; няма merge.
- Следваща стъпка: възстановяване/посочване на AGENTS.md и добавяне на отделен test-only workflow към същия PR branch, без publication и sync.

## 2026-12-25 — ALO parser governance and validation follow-up

- Доклад: `docs/agents/reports/20261225-alo-validation-followup.md`.
- PR: #9, branch `fix/alo-new-listing-layout`.
- Създаден е root `AGENTS.md` със scraper-специфични правила, адаптирани от REMI governance структурата.
- Създаден е изолиран workflow `.github/workflows/alo-parser-tests.yml`, който изпълнява само ALO parser unit tests; не стартира scraping, publish, history archive или REMI sync.
- Съществуващият тестов файл има 10 test methods.
- GitHub Actions run: [51790481626](https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/actions/runs/51790481626); последно наблюдаван статус `in_progress`, без потвърден резултат.
- Проверки 2–5 остават непотвърдени поради липса на реален ALO HTML/traceable real card examples и липса на безопасен card-only режим: текущият `scrape_alo()` отваря detail page за всяка обява и извлича телефон.
- Не са променяни `scraper.py`, `scraper_safety.py`, scraper функции, listing data/CSV/history/checkpoints, REMI код/данни или daily workflow.
- PR #9 остава Draft и не е merge-нат. Статус: `PARTIAL — NOT READY FOR MERGE`.

## 2026-12-25 — ALO parser isolated CI execution status

- Доклад: `docs/agents/reports/20261225-alo-validation-execution-status.md`.
- Потвърдено: GitHub Actions run 51790481626 изпълни ALO parser unit tests успешно; тестовият файл съдържа 10 метода.
- Потвърдено: run 51790786418 изпълни unit-test job успешно; зависимият live card-only validation job беше `queued` при последната проверка.
- Workflow `.github/workflows/alo-parser-tests.yml` е разширен с безопасна проверка на една реална ALO резултатна страница, без detail pages и без phone reveal.
- Непотвърдени: реалният HTML/selector резултат, seller classification върху реални карти, price/area/type върху реални карти и production missing-price/parse-error отчетът.
- Без промени по scraper production функции, scraper data, REMI код/данни или daily workflow. PR #9 остава Draft, без merge.
- Статус: `PARTIAL — NOT READY FOR MERGE`.


## 2026-12-25 — ALO live validation expansion to 17 Varna categories

- Доклад: `docs/agents/reports/20261225-143800-alo-17-category-live-validation.md`.
- PR #9, branch `fix/alo-new-listing-layout`; current work remains isolated to the test workflow and audit documentation.
- Разширен е `.github/workflows/alo-parser-tests.yml` към 17 предоставени URL адреса: 9 категории продажби и 8 категории наеми. Live проверката използва само DOM на резултатните карти и не отваря детайлни страници, не разкрива телефони и не записва обяви/данни.
- Тестовата логика е подравнена с production extraction за площ и тип; поправен е regex за фразите при договаряне на цена. Добавени са push path filters и concurrency за ограничаване на излишни повторни изпълнения.
- Unit tests: PASS в GitHub Actions run 51802978126 (10 test methods).
- Междинен невалиден run 51802648286: workflow версията на commit c270aba8... съдържаше празен списък категории (0 категории/0 карти) и е отчетен като невалиден, не като live резултат. Пълният allowlist е възстановен в commit cb228af077c5a3795a790bdaeae3e4c74e616a62 и проверен — 9 продажби + 8 наеми.
- Live 17-category job: все още IN PROGRESS към записа; run 51802978126, job 160150521097. Няма финални броячи за категориите към този момент.
- Статичен преглед на production `ALO_DEAL_PASSES` установи 7 категории продажби и 8 наеми; липсват продажба на хотели/мотели и заведения. Не са променяни `scraper.py` или production функции поради изричната граница на обхвата.
- Статичен преглед: липсваща цена увеличава `sites.alo.bg.missing_price`; налична, но невалидна цена извиква `record_parse_error`, което увеличава site/pass `parse_errors`. Production report counter end-to-end не е изпълнен.
- Seller ground-truth не е потвърден: няма предоставени реални примери с известен тип продавач; aggregate класификациите сами по себе си не доказват точност.
- Без промени по scraper production функции, CSV/history/checkpoints, REMI, Supabase, daily scraper workflow или dashboard. PR #9 остава Draft и не е merge-нат.
- Статус: `PARTIAL — NOT READY FOR MERGE`.


## 2026-12-25 — ALO 17-category live validation results and blockers

- Доклад с пълните резултати и разбивка по категории: `docs/agents/reports/20261225-143800-alo-17-category-live-validation.md`.
- GitHub Actions run 51802876867: unit tests SUCCESS (10 метода); live card-only validation SUCCESS.
- Проверени са 17/17 предоставени URL адреса: 9 продажби и 8 наеми. Всички са HTTP 200; 0 page errors; 0 празни категории; 435 карти; 435 линка; 435 заглавия; 406 publisher стойности. Не са отваряни detail pages и не е правен phone reveal.
- Извличане по текущия production label договор: 217/435 цени са намерени под label `Цена` и всички 217 са нормализирани в EUR; 218 карти не връщат стойност под този label; 0 намерени стойности са невалидни. Внимание: това не значи 218 реално безценови обяви — ALO показва други етикети за наеми и земеделска земя.
- Установени label mismatch-и: наемите показват `Месечен наем` (парцелите под наем — `Наем/Аренда`), а земеделските земи за продажба — `Цена на имота`. Production parser търси само `Цена`.
- Площ: 294/435 с текущата production логика `Квадратура` + fallback от заглавие. В къщи/хотели се среща `РЗП`, при земеделски земи — `Площ (кв.м)`; тези полета не се прихващат от текущия production lookup.
- Тип: detect_type връща стойност за 435/435 карти; това е покритие на детекцията, не ground-truth семантична проверка.
- Seller classifier: 168 agency, 245 unidentified, 22 private-person output. Няма известни ground-truth примери, затова точността не е потвърдена.
- Допълнително потвърдено от scraper.py: production `ALO_DEAL_PASSES` съдържа 7 sale + 8 rent категории; липсват sale hotels/motels и sale restaurants.
- Production missing-price/parse-error counters са проверени само статично; не е изпълнен end-to-end сценарий през `scrape_alo()`.
- Няма промени по production scraper функции/селектори, scraper data/CSV/history/checkpoints, REMI, Supabase, daily workflow или dashboard. Няма нов branch, няма merge.
- PR #9 остава Draft. Статус: `PARTIAL — NOT READY FOR MERGE`; откритите price/area/category gaps изискват отделно разрешение за production промени.


## 2026-12-25 — ALO validation final run confirmation

- Потвърден е финалният workflow run 51802978126 на head `ce4d7078078852f887ec78137ae9039ad531adef`: unit tests SUCCESS и live card-only validation SUCCESS.
- Резултатът е 17 категории (9 продажби + 8 наеми), 435 карти, 0 navigation errors, 0 празни категории; 0 detail pages и 0 phone reveal.
- Артефакт: https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/actions/runs/51802978126/artifacts/17855072421.
- Финалният отчет е обновен с този run и съдържа aggregate и per-category резултатите, както и откритите production несъответствия.
- PR #9 остава Draft, не е merge-нат. Статусът остава `PARTIAL — NOT READY FOR MERGE` поради price/area label mismatch-и, две липсващи sale категории в production passes, непотвърдена seller ground truth и неизпълнен production report counter test.


## 2026-12-25 — Общ одит на нормализацията за OLX.bg, ALO.bg и imot.bg

- Доклад: `docs/agents/reports/20261225-190023-shared-normalization-audit-all-sources.md`.
- Проверени са общите helper функции в `scraper.py`, извличането за трите сайта, крайният CSV договор, staging merge, dashboard history processing и REMI mapping.
- Потвърдено: `to_eur()`, `extract_sqm()`, `detect_type()` и `normalize_location()` са общи функции, но липсва пълен общ речник за ценови и площни термини.
- Площта се свежда до едно поле `Площ_квм`; не се различават чиста площ/ЧЗП, жилищна площ, обща площ, ЗП, РЗП и площ на земята. Не се пазят оригиналният етикет и произходът на стойността.
- Цената се свежда до EUR число или празна стойност; няма отделен ценови статус за „по договаряне“, „по запитване“, липсваща цена или неразпознат етикет. ALO извличането очаква етикет `Цена`, докато предходната live проверка установи и други етикети за наем и земеделска земя.
- Установена е и case mismatch възможност в `PROPERTY_TYPES`: `detect_type()` използва lowercase текст, но речниковите ключове `УПИ` и `ПИ` са с главни букви.
- Downstream зависимости: `FINAL_COLUMNS`, `merge_scrape_partitions.py`, `build_radar.py` и `sync_to_remi.py` използват едно поле за площ и едно за цена. Следователно бъдещата промяна е обща schema промяна, не само ALO parser корекция.
- Сравнени са общите нормализиращи секции между `main` и `fix/alo-new-listing-layout`; те са идентични. PR #9 остава open/Draft и не е merge-нат.
- Не са променяни scraper код, тестове, workflow-и, CSV/history/checkpoints, dashboard, REMI или база данни. Не са стартирани live тестове за OLX/imot.bg или production scraper workflow.
- Статус: `PARTIAL` — статичният одит е завършен; live проверката на етикетите в OLX и imot.bg остава NOT RUN.
- Следваща стъпка: отделно одобрение за утвърждаване на общия речник и canonical schema преди каквито и да е parser/schema промени.


## 2026-12-25 — Етап 2: общ речник и canonical schema за OLX.bg, ALO.bg и imot.bg

- Спецификация: `docs/agents/CANONICAL_NORMALIZATION_SCHEMA.md` (v1.0-draft).
- Индивидуален отчет: `docs/agents/reports/20261225-191615-canonical-normalization-dictionary-schema.md`.
- Дефиниран е общ слой след source-specific extraction, със запазване на оригиналните стойности, етикети, произход и статус.
- Цена: отделни статуси `available`, `negotiable`, `on_request`, `missing`, `non_eur_only`, `unrecognized_label`, `parse_error`; EUR-only numeric comparison и отделна периодичност за наем.
- Площ: отделни canonical типове за обща площ, ЧЗП/чиста застроена площ, чиста жилищна площ, жилищна площ, ЗП, РЗП, земя и неуточнена площ; една обява може да пази няколко area observations.
- Добавени са правила за тип/подтип, локация, телефон, продавач, спешност, provenance и сравнимост при scoring.
- Alias-ите са маркирани provisional до проверка с реални HTML примери от OLX, ALO и imot.bg. Документът изрично оставя за потвърждение BGN-only обработката, двусмисленото „чиста площ“, неуточнените „площ/квадратура“ и multiple-area observations.
- Проверен е публикуваният документ през GitHub; кодови тестове, live HTML проверки и production workflow: NOT RUN.
- Не са променяни scraper/parser код, CSV договор, тестове, workflow-и, dashboard, history/checkpoints, REMI или база данни. Не е създаван branch и не е извършван merge.
- PR #9 остава open/Draft, not merged.
- Статус: `COMPLETED` за създаването на спецификацията; не означава внедрена или live-валидирана нормализация.


## 2026-12-25 — Одит: точни полета от scraper до REMI

- Task ID: `IRV-PROPERTY-DATA-LINEAGE-20261225-04`.
- Отчет: `docs/agents/reports/20261225-193925-property-data-lineage-audit.md`.
- Scraper repo/branch: `DIMITAR-REALTOR/IMOTEN-RADAR-VARNA` / `fix/alo-new-listing-layout`.
- REMI repo е прегледано read-only на `main`, HEAD `63b84b7171eb936ace9a6d0b05845d0aef15f588`; Supabase production schema/data са проверени read-only в проект `celztqhnejrhabgutnho`.
- Проследени са източниковите полета за OLX/ALO/imot.bg, 19-те финални CSV колони, listing checkpoints JSONL, run diagnostics, history CSV, dashboard data, `scripts/sync_to_remi.py`, REMI API ingestion, таблиците `market_listings_raw`, `properties`, `market_listing_snapshots`, `market_listing_price_history`, `property_activity_log`, `listings` и UI за частни обяви.
- Потвърдени критични разминавания: parser-ът още конвертира BGN към EUR; няма VAT/ДДС структура; една площна колона смесва видове площ; няма структурирани floor/rooms/ideal shares; липсва rent period/price status; title се извежда от description; в REMI missing price може да се запише като 0.
- Потвърдено: пълният URL се пази в scraper `Източник` → REMI `url` и се показва в detail view на частната обява; не се показва като отделен линк на listing card.
- Read-only агрегат от production DB към момента: 36 840 market rows; 1 450 zero-price; 1 022 missing area; 7 126 missing subtype; 16 909 missing phone; 422 missing photo; 345 empty source_metadata; seller types: 5 141 private / 30 577 agency / 1 122 unknown.
- Правилата на възложителя са записани в индивидуалния отчет: EUR only/no BGN conversion; VAT included by default unless explicitly excluded; private-person exemption; ЧЖП и РЗП са различни понятия, без ЧЗП; обща площ водеща; plain площ водеща при парцел/склад; ideal/common shares отделно.
- Live HTML OLX/imot.bg и tests: NOT RUN. ALO е налична само предходна card-only проверка. Production scraper workflow и REMI import: NOT RUN.
- Променени файлове: само новият отчет и този append-only запис. Няма промени по код, тестове, workflow, CSV/history/checkpoints, dashboard, REMI код/API или база данни.
- Начален scraper HEAD: `cd098e0964d8b2a6c470bbd92431b92130a549c1`; branch остава `fix/alo-new-listing-layout`. HEAD преди Activity Log update: `84ecac33de4d4750b3cf09591fcf2723f6ec361e`.
- PR #9 остава open/Draft/not merged. Не е създаван branch.
- Статус: `COMPLETED` за read-only одита; всички корекции остават извън обхвата и не са внедрени.


## 2026-12-25 — Добавен CONTEXT.md

- Отчет: `docs/agents/reports/20261225-211547-context-md.md`.
- Само документация; код, данни и workflow-и не са променяни. Тестове: NOT RUN.


## 2026-12-26 — Branch synchronization and integration

- Task ID: `IRV-BRANCH-SYNC-20261226-01`.
- Report: `docs/agents/reports/20261226-190600-branch-sync-integration.md`.
- Start (UTC): `2026-12-26T19:06:00Z`.
- Initial state: `main` HEAD `0974da6ecd3ca19457cffebac9897fd670758f14`; ALO HEAD `ff990c9c5ee3c5aac2f70bb00570754611476f7a`; phone HEAD `e0a37c8f9d7891c8a4dbd3f3a162659b825a13f9`.
- Both feature branches are 2 commits behind `main`; ALO is 37 commits ahead and phone is 7 commits ahead of their common merge base.
- Planned: sync both existing branches with `main`, then integrate phone into ALO. No new branch.
- Explicitly out of scope: merge to `main`, branch deletion, force push, production workflows/data sync, secrets/environment changes.
- At log entry creation: no branch synchronization or feature-branch merge had been performed; runtime tests NOT RUN.
- Status: `IN PROGRESS`.


## 2026-12-26 — Branch synchronization and integration result

- Task ID: `IRV-BRANCH-SYNC-20261226-01`; report: `docs/agents/reports/20261226-190600-branch-sync-integration.md`.
- PR #10 merged current `main` into `fix/alo-new-listing-layout`: `b16d37c8f091bf9a0089a63fd99c1de45a3c8b37`.
- PR #11 merged current `main` into `fix/phone-capture-and-public-data`: `df8c69604658597835f1f73b01b666c21efca10d`.
- PR #12 merged the synchronized phone branch into the synchronized ALO branch: `50800542f38c0e518506f475b32a651eac3992f0`; GitHub reported a clean merge.
- ALO HEAD is now 49 commits ahead / 0 behind `main`; phone HEAD is 8 ahead / 0 behind `main`. `main` was not changed.
- PR #9 remains open/Draft and is not merged. Neither branch has been deleted.
- Automatic ALO parser validation runs `51995450203` and `51995446680` are queued for the integrated HEAD; test outcome pending.
- No production scraper workflow, REMI sync, secrets/environment change, force push or branch deletion.
- Status: `PARTIAL` — branch sync and integration complete; CI and post-merge code review pending.

## 2026-12-26 — Scraper seller scope, EUR/clean-area normalization and deduplication repair

- Task ID: `IRV-REPAIR-20261226-01`; report: `docs/agents/reports/20261226-170000-scraper-normalization-seller-dedup-repair.md`.
- Branch: `fix/alo-new-listing-layout`; baseline `50800542f38c0e518506f475b32a651eac3992f0`; current HEAD at log preparation `65da3361d5affe3fa25bff7d753b818ab442f58d`.
- OLX now runs only the private seller pass. ALO continues using `user_type=user`, excludes recognized company sellers and does not relabel unidentified publishers as private.
- imot.bg maps `fe_agkinds=0` to private; `2` and `4` to `Тип_продавач=агенция` plus `От_инвеститор=YES` as one builder/investor group compatible with REMI's seller enum. Bank and ЧСИ patterns are excluded. If login/filter evidence is absent, a missing `.seller` marker now yields `неидентифициран`, not private.
- Price parsing accepts explicit EUR only; BGN is not converted. Area parsing accepts explicit clean-area/ЧЗП labels only.
- Main scraper and staging merge now deduplicate only by the same non-empty URL or same positive price plus the complete identical description. Phone, area and description-prefix dedupe removed; no-price rows are not collapsed by description.
- Added 10 tests; CI workflow updated to discover all `tests/test_*.py` files. README and CONTEXT updated.
- REMI compatibility checked read-only: API seller enum is `private/agency/unknown`; builder/investor group remains `agency` plus `От_инвеститор=YES`. No REMI repo, API or database changes.
- Final-head CI run `52006223672` was IN PROGRESS at checkout; unit tests and ALO 17-category card-only validation are not yet confirmed on final HEAD. OLX/imot.bg live validation, production scrape and REMI sync: NOT RUN.
- Full canonical schema rollout (raw observations, multiple area values, VAT/period metadata and downstream schema changes) remains outside this repair.
- No new branch; `main` unchanged; PR #9 remains open/Draft/not merged. No production data or secrets changed.
- Status: `PARTIAL` — code changes implemented on the existing branch; final-head CI and live validation pending.

## 2026-12-26 — Scraper repair CI unit-test result

- Task ID: `IRV-REPAIR-20261226-01`; report: `docs/agents/reports/20261226-170000-scraper-normalization-seller-dedup-repair.md`.
- Final code/test commit `00448d8ccfc5b30b03a5b642853d3528ca0be6f5` was checked by GitHub Actions run `52006223672`.
- Job `ALO parser unit tests` completed with `SUCCESS`; it ran `python -m unittest discover -s tests -p "test_*.py" -v`.
- Dependent ALO 17-category card-only validation was `IN PROGRESS` at checkout at the time of this log update. It does not open listing detail pages or reveal phones.
- OLX/imot.bg live checks, production scraper and REMI sync remain `NOT RUN`.
- Status: `PARTIAL` — unit tests pass; live ALO validation and production checks remain outstanding.


## 2026-12-26 — Изолиран live workflow за OLX.bg и imot.bg

- Task ID: `IRV-20261226-LIVE-OLX-IMOT`; доклад: `docs/agents/reports/20261226-223200-olx-imot-isolated-live-validation.md`.
- Branch: `fix/alo-new-listing-layout`; PR #9 остава Open/Draft, не е merge-нат. `main` не е променян.
- Добавен е `.github/workflows/olx-imot-isolated-live-validation.yml` с два независими job-а и ограничен обем — една резултатна страница за всеки OLX sale/rent pass и една страница за всеки imot.bg pass.
- Използва се само `SCRAPE_STAGING_ONLY=1`; OLX private pass е единственият активен, телефоните са изключени; imot.bg изисква съществуващите login secrets, без detail pages/phone reveal.
- CSV и checkpoints остават само във временния runner workspace и не се качват. Artifact-ът е само агрегирано резюме без обяви, URL-и, описания, телефони или credentials.
- GitHub Actions run `52018934107`: стартиран на head `f355fa6e12e7d02b6b3b55ec967abbc162751377`; при последната проверка OLX job `160838466016` е `in_progress`, imot.bg job `160838465619` е `queued`.
- Live резултати: IN PROGRESS / NOT YET CONFIRMED. Отделен брояч за изключени банки/ЧСИ липсва в текущия report и не се представя като измерен.
- Production scraper, merge, publish, archive, history, dashboard и REMI sync: NOT RUN. Няма промяна по production workflow, secrets или `main`.
- Статус: `PARTIAL` — изолираният workflow е създаден и стартиран; финалните live резултати чакат завършване на двата job-а.


## 2026-12-27 — OLX.bg и imot.bg isolated live validation — финални резултати

- Task ID: `IRV-20261226-LIVE-OLX-IMOT`; отчет: `docs/agents/reports/20261226-223200-olx-imot-isolated-live-validation.md`.
- GitHub Actions run `52018934107`: двата job-а са `SUCCESS`; OLX job `160838466016`, imot.bg job `160838465619`.
- OLX: 2 страници, 82 обяви (42 продажби/42 наеми), 82 частни лица, 82 EUR цени, 3 clean-area стойности, 0 parse errors, 0 timeouts; phone extraction OFF.
- imot.bg: 5 страници отчетени общо, 197 обяви, 41 частни лица, 152 агенции, 4 неидентифицирани, 190 EUR цени, 0 clean-area стойности, 81 builder/investor YES markers, 0 parse errors, 0 timeouts; трите seller filter pass-а са потвърдени; detail pages/phone extraction OFF.
- Ограничение: по една резултатна страница на pass; това е live smoke test, не пълен scrape и не ground-truth проверка.
- Критични резултати за follow-up: clean area е 3/82 при OLX и 0/197 при imot.bg; 7 imot.bg записа нямат намерена EUR цена. Не се заключава, че полетата липсват в източника — необходима е проверка на етикетите/селекторите.
- Броячът за изключени банки/ЧСИ не е инструментирован; количественото изключване не е потвърдено от summary.
- Не са качвани listing CSV/checkpoints и не са извършвани production scrape, merge, publish, archive, history write, dashboard update или REMI sync.
- `main` не е променян; PR #9 остава Open/Draft/not merged.
- Статус: `COMPLETED — technical smoke test passed; parser correctness partially unverified`.
