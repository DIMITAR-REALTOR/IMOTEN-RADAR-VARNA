# Изолиран live тест на OLX.bg и imot.bg

- Task ID: IRV-20261226-LIVE-OLX-IMOT
- Начало (UTC): 2026-12-26T22:32:00Z
- Край (UTC): 2026-12-26T22:39:51Z
- Repository: DIMITAR-REALTOR/IMOTEN-RADAR-VARNA
- Branch: `fix/alo-new-listing-layout`
- Run: [52018934107](https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/actions/runs/52018934107)
- Run head: `f355fa6e12e7d02b6b3b55ec967abbc162751377`
- PR #9: Open/Draft, not merged.
- Main: `0974da6ecd3ca19457cffebac9897fd670758f14`, unchanged.

## Обхват и ограничения

Изпълнени са два независими live staging job-а за Варна. Всеки pass е ограничен до една резултатна страница. Използван е `SCRAPE_STAGING_ONLY=1`. OLX е само за частни лица; телефоните са изключени. imot.bg използва login и трите seller filter pass-а; detail pages и телефонно извличане са изключени. CSV и checkpoints не са качвани; качени са само агрегирани JSON summaries.

Не е стартиран production workflow `.github/workflows/scraper.yml`. Няма merge, publish, archive, history write, dashboard update или REMI sync.

## Резултати

### OLX.bg

- Job `160838466016`: SUCCESS.
- Обходени страници: 2 — 1 продажба и 1 наем.
- Обяви: 82 — 42 продажби и 42 наеми.
- Класификация: 82 частни лица.
- EUR цени: 82/82.
- Чиста площ: 3/82.
- Parse errors: 0.
- Timeouts: 0.
- Телефонно извличане: изключено.
- Лимитът от една страница на pass е достигнат; това е ограничена извадка, не пълен обход.

### imot.bg

- Job `160838465619`: SUCCESS.
- Обходени страници: 5 общо; отчетени са три sale seller-filter pass-а, по една страница за `fe_agkinds=0`, `2`, `4`.
- Обяви: 197 общо.
- Класификация: 41 частни лица, 152 агенции, 4 неидентифицирани.
- EUR цени: 190/197.
- Чиста площ: 0/197.
- Маркер builder/investor: YES при 81 обяви.
- Seller filters confirmed: true.
- Parse errors: 0.
- Timeouts: 0.
- Detail-page fetch и телефонно извличане: изключени.
- Лимитът от една страница на pass е достигнат; това е ограничена извадка, не пълен обход.

## Изводи и блокери

1. **OLX:** seller scope и EUR price extraction са покрити в тази извадка; чистата площ се открива само в 3 от 82 обяви. Трябва да се провери дали останалите карти нямат изричен етикет за чиста площ или parser-ът пропуска реални стойности.
2. **imot.bg:** seller filter login/pass-овете са потвърдени и класификацията връща частни лица/агенции/неидентифицирани. Въпреки това clean-area extraction е 0/197 — критичен сигнал за проверка на label/selector или за липса на изрично обозначена чиста площ в картите.
3. imot.bg намира EUR цена при 190/197; 7 записа нямат открита EUR цена. Не се прави извод дали са без цена, с друг етикет или parser пропуск без преглед на безопасни примери.
4. Builder/investor маркерът е YES при 81 записа. Това е маркерно покритие, не независимо потвърждение на всеки класифициран продавач.
5. Няма брояч за изключени банки/ЧСИ в summary/report. Следователно количественото изключване на тези обяви не е доказано от този тест.
6. Няма проверка на пълнотата отвъд първата страница на всеки pass; няма detail-page ground truth.

## Проверки и странични ефекти

- И двата GitHub Actions job-а са завършили SUCCESS.
- Parse errors и timeouts са 0 и за двата източника.
- Не са качвани listing CSV, checkpoints, URLs, описания, телефони, credentials или cookies.
- Не са променяни main, production workflow, production данни, REMI код/API или база данни.
- PR #9 остава Open/Draft, not merged.

## Финален статус

**COMPLETED — live smoke test изпълнен успешно технически; parser correctness не е напълно потвърдена.** Основни открити проблеми за следващата работа: чиста площ (OLX 3/82; imot.bg 0/197), 7 imot.bg записа без EUR цена и липса на измерим брояч за изключване на банки/ЧСИ.
