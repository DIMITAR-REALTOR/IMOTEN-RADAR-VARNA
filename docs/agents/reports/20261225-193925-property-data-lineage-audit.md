# Одит: точни полета за един имот — scraper, logs, dashboard и REMI

## 1. Идентификация
- Task ID: `IRV-PROPERTY-DATA-LINEAGE-20261225-04`.
- Заявена идентичност: ChatGPT чрез GitHub connector и Supabase MCP; не е независимо удостоверена.
- Начало (UTC): `2026-12-25T19:39:25Z`.
- Край (UTC): `2026-12-25T19:42:20Z`.
- Scraper repository: `DIMITAR-REALTOR/IMOTEN-RADAR-VARNA`.
- Одобрен branch: `fix/alo-new-listing-layout`.
- Начален HEAD: `cd098e0964d8b2a6c470bbd92431b92130a549c1`.
- Краен HEAD след документационните commit-и: ще бъде записан в Activity Log; текущият branch е останал същият.
- PR #9: open, Draft, not merged; base `main`; head преди този отчет `cd098e0964d8b2a6c470bbd92431b92130a549c1`.
- REMI repository: `DIMITAR-REALTOR/remi-ai-bg`, read-only branch `main`, HEAD `63b84b7171eb936ace9a6d0b05845d0aef15f588`.
- Supabase production project: `celztqhnejrhabgutnho`, status `ACTIVE_HEALTHY`, PostgreSQL 17.6.
- `docs/agents/REPORT_TEMPLATE.md`: NOT FOUND. `CONTEXT.md`: NOT FOUND. Следвана е структурата от root `AGENTS.md`.
- Работното дърво не може да бъде прочетено през GitHub connector; не се твърди, че е clean.
- `AGENTS.md` беше прочетен преди работа.

## 2. Задача и бизнес цел
Да се установи за една обява какви данни се извличат от OLX.bg, ALO.bg и imot.bg, къде се пазят в CSV/история/logs/dashboard, как се преобразуват и кои колони/екрани в REMI ги приемат и показват.

Целта е точна картина на текущото състояние, а не предложение за нова схема или промяна на кода.

## 3. Задължителни бизнес правила, дадени от възложителя
Тези правила са критерий за сравнение на текущата реализация:
- Цена се пази и анализира само в EUR. Няма BGN стойности и няма превалутиране от лева.
- ДДС: изрично „без ДДС“ → без ДДС; изрично „с ДДС“ → с ДДС; ако не е посочено → приема се с ДДС; обява от потвърдено частно лице → освободена от ДДС.
- Оригиналният линк към всяка обява се пази и се показва в частните обяви на REMI.
- „Чиста площ“ = ЧЖП. Не използваме ЧЗП; уточнението на възложителя е, че предвиденото от него понятие е РЗП (разгъната застроена площ).
- РЗП се различава от ЧЖП; площите не се смесват.
- „Обща площ“ е водещата площ за обявата. При парцел или склад, ако е дадено само „Площ“, тя е водеща.
- Разпознават се и се пазят отделно идеални части от сграда, парцел, двор и земя, включително „ид.ч.“, „ид.части“, „общ.ч“, „общи части“.
- Етаж, етажност, брой стаи, телефон, снимки, описание, тип и подтип са отделни характеристики; не се извеждат като структурирани факти, ако източникът не ги дава.

## 4. Проверени източници и среда
### Scraper repo
- `AGENTS.md`, `README.md`.
- `scraper.py`, `scraper_safety.py`.
- `scripts/merge_scrape_partitions.py`, `scripts/build_radar.py`, `scripts/sync_to_remi.py`.
- `.github/workflows/scraper.yml`, `.github/workflows/sync-checkpoints-to-remi.yml`.
- `docs/agents/CANONICAL_NORMALIZATION_SCHEMA.md` и предходните одити.

### REMI repo
- `supabase/schemas/public/tables/market_listings_raw.sql`.
- `supabase/schemas/public/tables/properties.sql`.
- `supabase/schemas/public/tables/market_listing_price_history.sql`.
- `supabase/schemas/public/tables/property_activity_log.sql`.
- миграции за seller type, private listing archive, history idempotency и property subtype.
- `src/routes/api.v1.market.import.ts`.
- `src/routes/_app.dashboard.listings.tsx`.
- `src/routes/_app.dashboard.market-listing.$id.tsx`.
- `src/lib/property-taxonomy.ts`, `src/integrations/supabase/types.ts`.

### Production database — read-only
- `list_tables(verbose=true)` за `public`.
- Read-only aggregate SQL върху `public.market_listings_raw`.
- Няма INSERT/UPDATE/DELETE/DDL, няма миграции и няма промяна на Supabase.

## 5. Какво реално се извлича от трите сайта

### OLX.bg
От картата:
- заглавие;
- цена от `[data-testid="ad-price"]`;
- локация и дата;
- URL;
- една основна снимка.

От детайлната страница:
- текст на описанието (заглавие + описание, до 600 знака);
- първата разпозната площ от общия `extract_sqm()`;
- телефон само ако е активирано влизането и `OLX_FETCH_PHONES=1`; в workflow по подразбиране е `0`.

Тип продавачът се задава от отделните URL passes за частно лице/агенция. Типът сделка се задава от pass-а продажба/наем.

### ALO.bg
От картата:
- заглавие, URL, подател/publisher, локация;
- параметри, извлечени само по етикети `Цена`, `за кв.м`, `Вид на имота`, `Квадратура`;
- кратко описание, една основна снимка.

От детайлната страница:
- телефон чрез reveal;
- площ чрез общия extractor, ако липсва от картата.

Продавачът се класифицира от publisher и текст; URL параметърът `user_type=user` не е самостоятелно доказателство за частно лице.

Предходният изолиран ALO live run `51802978126` е проверил 17 категории и 435 карти, без отваряне на детайлни страници. В него са наблюдавани етикети `Месечен наем`, `Наем/Аренда`, `Цена на имота`, `РЗП` и `Площ (кв.м)`, които текущите lookup-и по `Цена` и `Квадратура` не покриват напълно.

### imot.bg
От картата:
- заглавие/тип от `.zaglavie a.title`;
- локация;
- цена;
- текстът от `.info`;
- телефон, ако присъства в `.info`;
- площ от заглавие + `.info`;
- една снимка;
- маркер за „нова обява“.

Пълното описание от детайлната страница е опционално и по подразбиране е изключено (`IMOT_FETCH_FULL_DESC=0`). Тип продавач се определя от `.seller` маркер или от логнатия `fe_agkinds` филтър, когато е наличен.

### Общи ограничения на извличането
- Няма отделно поле за оригинално заглавие; то се вгражда в `Описание`.
- Няма отделно извличане на етаж, етажност, брой стаи/спални, изложение, отопление, строителна година, акт, състояние, обзавеждане или паркомясто като структурирани колони. Ако тези данни са в текста, остават само в описанието.
- Няма извличане на име на продавача като самостоятелно поле; ALO publisher се използва само за класификация.
- Не се извлича цялата галерия. Запазва се само една основна снимка.
- Няма структурирани полета за ЧЖП, РЗП, ЗП, обща площ, площ на земя, общи части или идеални части.

## 6. Текущ договор на scraper CSV

`scraper_safety.py:FINAL_COLUMNS` дефинира 19 колони. Това е финалният договор за текущия CSV и историята:

| CSV колона | Текущо значение и произход | Ограничение |
|---|---|---|
| `Тип_имот` | Общ тип: апартамент, къща, парцел, земеделска, гараж, офис, търговски, друго | Не е подтип; няма отделно поле за стаи/подтип. |
| `Тип_продавач` | частно лице / агенция / неидентифициран | Не пази оригиналното име на publisher и доказателството. |
| `Тип_сделка` | продажба / наем | Няма период на наема (месец/ден/година). |
| `Локация-район` | Нормализиран район/локация | Градът Варна се задава в sync; няма адрес, координати или отделни район/местност. |
| `Площ_квм` | Една числова площ, получена от първото съвпадение на общия extractor | Не съдържа тип площ, етикет или произход; десетичната част се закръгля до цяло число. |
| `Цена` | Цяло число, резултат от `to_eur()` | Суровият текст/етикет/валута не се пазят; текущият код все още превалутира BGN към EUR. |
| `Цена_кв.м` | Цена на квадратен метър, изчислена от `Цена / Площ_квм` при липса на стойност | Изчислява се върху неразграничена площ и може да е несъпоставима. |
| `Телефон` | Един или повече номера, нормализирани чрез премахване на интервали, тирета, скоби и `tel:`; разделител ` | ` | OLX е изключен по подразбиране; при липса на телефон стойността е празна. |
| `Описание` | Заглавие + достъпен текст; почиства се и се ограничава до 800 знака във финалния CSV | Не е пълният текст при всички сайтове; не е отделено оригинално заглавие. |
| `Източник` | Пълният URL към оригиналната обява | Това е колоната, която остава във финалния CSV като постоянен линк. |
| `Снимка_URL` | URL към една основна снимка | Не е галерия. |
| `Снимка_локална` | Относителен път към локално свален cover файл в `data/photos/` | Локалният файл не се качва в REMI като снимков asset. |
| `Дата_обява` | Текстова дата/маркер от сайта | ALO често е празно; imot.bg може да запише „Нова обява“, което не се парсва като дата. |
| `Спешност` | YES/NO от regex върху описанието | Не пази конкретната фраза/доказателство. |
| `Ново_строителство` | YES/празно от текстова евристика | Не е потвърдено от структуриран сайтов атрибут. |
| `От_инвеститор` | YES/празно от текст/publisher евристика или imot filter | Сигнал, не винаги потвърден факт. |
| `Неопределено` | YES, ако типът е друго/неопределено/празно | Състояние за уточняване. |
| `Класификация_сигурна` | YES/празно, според текущата класификация | Не е оценка за увереност с ниво/обосновка. |
| `ID_обява` | Стабилен URL-derived идентификатор | Не е ID на самия имот; различни обяви могат да описват един имот. |

Допълнителни важни детайли:
- Междинният ред на парсера съдържа и `Линк`, `Локация`, `Цена_на_квм`; финалният CSV ги нормализира/преименува или премахва. `Източник` остава пълният URL.
- `Цена` се преобразува до integer; `Площ_квм` също до integer.
- Финалното описание се почиства и съкращава до 800 знака.
- Дедупликацията е по URL, после по цена + първите 50 знака от описанието, след това телефон + цена + площ. Телефон самостоятелно не е достатъчен за сливане.

## 7. Логове, checkpoints, история и dashboard

### Run diagnostics — `data/scrape_report.json`
Това е отчет за изпълнението, а не подробен лог на всеки имот. Пази:
- `started_at`, `finished_at`, `complete`, `errors`;
- по сайт: `status`, `pages`, `listings`, `categories`, `passes`, `timeouts`, `parse_errors`, `limit_reached`, `reason`;
- по pass: страници, обяви, timeout-и, parse errors, лимит, причина за спиране и продължителност;
- допълнителни броячи като `missing_price`, `checkpoint_rows`, `out_of_scope_listings_removed` и локации извън обхвата.

### Listing checkpoints — JSONL
`checkpoint_listing()` записва отделен JSON ред за всяка обработена обява, веднага след парсването. Съдържа междинния ред с `Цена`, `Площ_квм`, `Цена_на_квм`, `Локация`, `Описание`, `Линк`, `Снимка_URL`, `Дата_обява`, `Източник`, `ID_обява`, `Спешност`, `Телефон`, `Тип_имот`, `Тип_продавач`, `Тип_сделка`, `Ново_строителство`, `От_инвеститор`.
- Това е най-близкото до property-level лог.
- Checkpoints се качват като GitHub Actions artifacts (90 дни). При непълен/неуспешен run се архивират компресирани в `data/scrape_checkpoints/run-ID/`; при два успешни scrape job-а не се архивират в repo.
- Diagnostics artifact се пази 14 дни.

### Успешна история
- `data/properties_varna.csv`: последният публикуван snapshot.
- `data/history/properties_varna_YYYY-MM-DD_run-ID-attempt.csv`: append-only история със същия финален CSV договор.
- `data/photos/`: локални основни снимки.
- `data/source_snapshot_status.json`: статус и дата на обновяване по сайт.
- При непълен source се запазва предишният snapshot за него.

### Dashboard `build_radar.py`
От history CSV се изгражда JSON за радара с полета: `tip`, `tip_fine`, `loc`, `sqm`, `price`, `ppm`, `phone`, `desc`, `link`, `date`, `urgent`, `src`, `rent`, `newBuild`, `fromInvestor`, `seller`, `photo`, `uncertain`, `classification`, `firstSeen`, `lastSeen`, `timesSeen`, `reductionCount`, `lastReductionDate`, `monthly`, `daysSpan`, `marketDays`, `staleSource`, `active`, `isNew`, `drop`.
- Подтипът `tip_fine` се извежда допълнително от типа + описанието, а не идва от scraper колона.
- Етаж, стаи, ДДС, вид площ и идеални части не присъстват в dashboard data model.

## 8. Реалният mapping към REMI

### 8.1. `scripts/sync_to_remi.py:row_to_property()`
Един CSV ред се преобразува така:

| Scraper CSV | REMI payload | Какво става |
|---|---|---|
| `Източник` / `Линк` | `source_url` | Пълният URL се запазва. |
| URL host | `source` | `olx_bg`, `alo_bg`, `imot_bg`. |
| `ID_обява` или URL hash | `source_listing_id` | Стабилен ID на обявата. |
| `Тип_продавач` | `seller_type` | private / agency / unknown. |
| `Телефон` | `seller_phone` | Телефон или null. |
| Всички CSV колони | `source_metadata` | Целият ред се пази като JSON map от string стойности. |
| `Описание` | `description` | Текстът от scraper-а. |
| Първото изречение на `Описание` | `title` | Заглавието се извежда от описанието; не е отделно запазено оригинално заглавие. |
| `Цена` | `price_eur` | Числова EUR цена. Невалидната стойност става null в Python; API после може да я запише като 0. |
| `Площ_квм` | `area_sqm` | Една обща площ без семантичен тип. |
| `Тип_имот` | `property_type` | Общ тип. |
| Заглавие + описание + тип | `property_subtype` | Класифицира се от REMI endpoint; не идва като scraper поле. |
| `Тип_сделка` | `transaction_type` | sale / rent. |
| фиксирана стойност | `city` | `Варна`. |
| `Локация-район` | `neighborhood` | Нормализираният район. |
| `Спешност` | `urgency` | YES/NO текст. |
| `Ново_строителство` | `is_new_construction` | Boolean. |
| `От_инвеститор` | `is_from_investor` | Boolean. |
| `Снимка_URL` | `photo_url` | URL към основната снимка. |
| `Дата_обява` | `listing_date` | Парсва се; неразпознат маркер става null. |

`Цена_кв.м` не се изпраща като отделно поле от Python payload-а; REMI API изчислява `price_per_sqm` от `price_eur / area_sqm`. Полетата VAT, VAT basis, rent period, floor, rooms, area type, multiple areas, ideal/common shares, raw price text, raw currency, original title и photo gallery не се изпращат като структурирани свойства.

### 8.2. REMI ingestion
- Workflow-ът в scraper repo изпраща към `/api/v1/market/import`.
- Endpoint: `src/routes/api.v1.market.import.ts`.
- Входният schema приема `source_url`, seller, phone, title, description, source_metadata, price_eur, area_sqm, property_type, transaction_type, city, neighborhood, urgency, new construction, investor, photo_url, listing_date и history/status timestamps.
- `property_subtype` се изчислява в endpoint чрез `classifyProperty()` от title, description и source type.
- Нов ред с липсваща цена може да получи `price_eur = 0`, защото endpoint-ът използва `preferIncoming(...) ?? 0`. В live DB се виждат записи с нулева цена; няма отделен price status.
- API route не задава `category` от seller_type при изграждането на новия ред; колоната съществува в DB, но този import mapping не я попълва.
- `source_metadata` пази пълния CSV ред, но това не превръща данните в отделни searchable/typed колони.

## 9. Точни таблици в текущата production база

### 9.1. `public.market_listings_raw` — основната таблица за скрейпнати изходни обяви
Текущи колони, проверени с live `list_tables(verbose=true)`:
- Идентичност/произход: `id`, `source`, `source_listing_id`, `url`.
- Съдържание: `title`, `description`, `photo_url`.
- Цена/площ: `price_eur`, `area_sqm`, `price_per_sqm`.
- Класификация: `property_type`, `property_subtype`, `category`, `transaction_type`, `seller_type`, `urgency`, `is_new_construction`, `is_from_investor`.
- Локация: `city`, `neighborhood`.
- Контакт: `seller_phone`, `seller_phone_manual`.
- Дата/състояние: `listing_date`, `date_label`, `first_seen_at`, `last_seen_at`, `status`, `inactive_at`, `listing_date_override`, `created_at`, `updated_at`.
- Допълнителни данни: `source_metadata` (JSONB).
- НЯМА отделни колони за VAT, price status, rent period, floor, floors count, rooms, ЧЖП, РЗП, ЗП, обща площ, площ земя, ideal shares/common parts, gallery или raw price.

### 9.2. `public.properties` — вътрешен REMI имотен профил
Колони:
`id`, `reference_number`, `agency_reference_number`, `agency_id`, `assigned_broker_id`, `created_by`, `title`, `property_type`, `property_subtype`, `city`, `neighborhood`, `area_sqm`, `rooms`, `floor`, `created_at`, `updated_at`.

Критично: trigger-ът `link_private_market_listing_to_property()` при автоматично създаване на профил от частна обява попълва само title, property_type, city, neighborhood, area_sqm и timestamps. Не прехвърля `property_subtype`, `rooms`, `floor`, description, price, phone или photo. Полетата rooms/floor съществуват в таблицата, но scraper ingestion не ги подава.

### 9.3. Други свързани таблици
- `public.market_listing_snapshots`: `id`, `market_listing_id`, `source`, `source_listing_id`, `captured_at`, `snapshot` (JSONB). Trigger пази цялото състояние на market listing като JSON snapshot.
- `public.market_listing_price_history`: `id`, `listing_id`, `price_eur`, `recorded_at`. Пази само история на цената, не останалите полета.
- `public.property_activity_log`: `id`, `property_id`, `listing_id`, `market_listing_id`, `agency_id`, `broker_id`, `actor_id`, `action`, `old_values`, `new_values`, `created_at`. Trigger-ът за market listing логва само когато `seller_type='private'`; old/new values са JSONB.
- `public.listings`: отделна таблица за брокерски/публикувани обяви, не за директното scraper ingestion. Има `title`, `description`, `price_eur`, `property_type`, `area_sqm`, `rooms`, `floor`, `city`, `neighborhood`, `status`, `photos[]`, `external_id`, `source_url`, `source`, `last_synced_at`, `transaction_type`, `property_id`, `agency_id`, `listing_date`, `listing_ref` и идентификаторни/времеви колони. Този scraper sync не записва scraped listing директно в `public.listings`.

## 10. Какво показва REMI UI за частна обява
- В „Обяви“ картата за source private property показва тип имот, район/град, площ, стаи ако са налични, източник и цена.
- При отваряне на частната обява се показва основната снимка, бутон/линк „Отвори оригиналната обява“ към `market_listings_raw.url`, статус, заглавие, телефон, цена, тип, сделка, площ, град, квартал и описание.
- „Още запазена информация от източника“ визуализира `source_metadata` key/value.
- „Пълна история на информацията“ визуализира snapshot-ите от `market_listing_snapshots`.
- Следователно оригиналният линк е запазен и се вижда в detail view; не е отделен линк на самата карта в списъка.
- UI формата за корекция на частната обява не предлага структурирани полета за подтип, етаж, етажност, стаи, вид площ, идеални части или ДДС.

## 11. Проверка на текущите данни в production — агрегирано, без лични данни
Read-only SQL върху `public.market_listings_raw` към момента на проверката върна:
- 36 840 записа общо;
- 1 450 с `price_eur = 0`;
- 1 022 без положителна площ;
- 7 126 без подтип;
- 16 909 без телефон;
- 422 без снимка;
- 345 с празен `source_metadata`;
- 5 141 `private`, 30 577 `agency`, 1 122 `unknown`.

Това показва, че реалният текущ поток в REMI не е само от частни обяви. Scraper-ът обхожда и агенционни резултати; изгледът „Частни обяви“ е филтриран по `seller_type='private'`.

## 12. Основни разминавания спрямо зададените правила
1. **Валута — BLOCKER:** `to_eur()` все още превалутира текст с лева по `BGN_TO_EUR`; закръгля до цяло евро и не пази суровия текст. Това противоречи на правилото „само EUR, без BGN и без превалутиране“.
2. **ДДС — BLOCKER:** няма VAT колона, VAT status, gross/net marker или правило за освобождаване при частен продавач. Цената се записва без VAT контекст.
3. **Площ — BLOCKER:** една стойност `Площ_квм` смесва семантики. Не различава ЧЖП, РЗП, обща площ, ЗП, земя и площ на склад. Не пази етикет/произход; цената на кв.м може да се изчисли върху несъпоставима площ.
4. **Идеални/общи части — GAP:** няма структурирани полета за вид идеални части или общи части. Остават само в текста на описанието, ако са извлечени в него.
5. **Етаж/етажност/стаи — GAP:** не се извличат като структурирани стойности от scraper-а. REMI има `properties.floor` и `properties.rooms`, но importer trigger не ги попълва.
6. **Подтип — PARTIAL:** REMI го класифицира от текст, но scraper CSV няма подтип; в `properties` trigger-ът не го прехвърля. 7 126 market rows нямат subtype към момента на aggregate проверката.
7. **Цена/период на наем — GAP:** няма price status или периодичност (месечен/дневен/годишен); липсваща цена може да стане 0 в REMI.
8. **Заглавие — GAP:** оригиналното заглавие не е отделна scraper колона; REMI title се извежда от първото изречение на описанието.
9. **Снимки — PARTIAL:** само една основна снимка; локалното копие остава в scraper repo, REMI пази URL към оригиналната снимка.
10. **Линк — OK с UI уточнение:** пълният URL се пази като `Източник` → `url` и се показва на detail page, не като отделен линк на картата в списъка.
11. **Продавач — PARTIAL:** в REMI има 5 141 private, 30 577 agency и 1 122 unknown в aggregate заявката; ALO seller е класификация по publisher/text, а не гарантирано сайтово доказателство.
12. **Типове имоти — GAP:** scraper общият речник има несъответствие с `УПИ`/`ПИ`: текстът се lower-case-ва, а ключовите думи са с главни букви.

## 13. Проверки, ограничения и статус
- AGENTS.md: READ.
- README.md: READ.
- CONTEXT.md: NOT FOUND.
- REPORT_TEMPLATE.md: NOT FOUND.
- Scraper code/schema/workflow: STATICALLY INSPECTED.
- REMI code/schema/UI: STATICALLY INSPECTED at REMI main HEAD above.
- Supabase production schema: ENVIRONMENT VERIFIED through read-only `list_tables`.
- Supabase production data aggregates: ENVIRONMENT VERIFIED through read-only SELECT.
- Live HTML OLX and imot.bg: NOT RUN in this task; no current HTML fixture was captured.
- ALO live: only prior card-only validation run is available; it did not open detail pages.
- Unit/integration tests: NOT RUN.
- Production scraper workflow: NOT RUN.
- REMI import: NOT RUN.
- Code/schema/data/UI changes: NONE.
- Documentation changes: this report and append-only Activity Log entry only.
- New branch/merge/PR state change: NONE.

## 14. Следваща стъпка
Този доклад описва текущото състояние и точните пропуски. Следващата техническа работа, ако бъде възложена отделно, трябва да подреди корекциите по общия договор: EUR-only и VAT; водеща площ + отделни площни наблюдения; тип/подтип; етаж/стаи; идеални/общи части; заглавие, снимки и източников provenance. Внедряването трябва да обхване scraper → CSV/history → merge/dashboard → REMI API → market_listings_raw → properties → UI, а не само парсера.

## 15. Финален статус
`COMPLETED` за read-only проследяване на текущия data flow и проверка на production schema/data. Не означава, че посочените разминавания са поправени.
