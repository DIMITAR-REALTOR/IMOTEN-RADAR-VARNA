# Етап 2 — общ речник и canonical schema за всички източници

## 1. Идентификация
- Task ID: `IRV-CANONICAL-SCHEMA-20261225-02`
- Заявена идентичност: ChatGPT чрез GitHub connector; не е независимо удостоверена.
- Начало (UTC): 2026-12-25T19:16:15.493Z
- Край (UTC): 2026-12-25T19:17:42.573Z
- Repository: `DIMITAR-REALTOR/IMOTEN-RADAR-VARNA`
- Branch: `fix/alo-new-listing-layout`
- Начален HEAD: `76c3056f742e53cc3cf4334bdc478f1a1f9ae56b`
- Краен HEAD: `1669c342889b4187d42ad804da96ad21f27c118b`
- PR #9: open, Draft, not merged; GitHub connector върна `mergeable=true`.
- Шаблон `docs/agents/REPORT_TEMPLATE.md`: не е намерен при предходната проверка.
- Работно дърво: недостъпно чрез наличния GitHub connector.

## 2. Задача и разрешен обхват
Потребителят одобри Етап 2: общ речник и canonical schema за OLX.bg, ALO.bg и imot.bg, без промени по парсерите.

Разрешени и променени файлове:
- `docs/agents/CANONICAL_NORMALIZATION_SCHEMA.md` — нова спецификация;
- този индивидуален отчет;
- `docs/agents/ACTIVITY_LOG.md` — допълнен запис.

Извън обхвата и непроменени:
- scraper/parser функции, селектори и extraction;
- CSV договорът в production, тестове и workflow-и;
- история, checkpoints, staging, визуализация и scoring implementation;
- REMI, API/payload, бази данни и миграции;
- нов branch, merge, PR status changes.

## 3. Изготвена спецификация

Създаден е `docs/agents/CANONICAL_NORMALIZATION_SCHEMA.md` (версия `1.0-draft`), общ за трите източника. Той дефинира:

1. Общи правила за нормализация на текст, aliases, съкращения, пунктуация и двусмислие.
2. Цена: `available`, `negotiable`, `on_request`, `missing`, `non_eur_only`, `unrecognized_label`, `parse_error`; EUR-only numeric comparison; original text/currency retained; rent period separated.
3. Площи като отделни типове: обща площ, ЧЗП/чиста застроена площ, чиста жилищна площ, жилищна площ, ЗП, РЗП, земя и неуточнена площ.
4. Area observations с original label/value, source location, status, confidence и common-parts flag; позволява няколко различни площи в една обява.
5. Тип и подтип имот, включително проектната жилищна таксономия.
6. Локация и provenance.
7. Телефон, продавач и спешност с отделни статуси.
8. Съпоставимост и scoring по текущите проектни точки: цена под средната +3, потвърдено частно лице +5, спешност +3, първи/последен етаж -3.
9. Правила за бъдеща backward-compatible промяна на CSV и downstream потребителите, без да се променя текущата схема на този етап.
10. Матрица за бъдеща валидация на aliases по OLX, ALO и imot.bg.

## 4. Важни решения, оставени за потвърждение

Документът е `1.0-draft`, не представя непроверени aliases като потвърдени. Преди внедряване трябва да се потвърдят:

- BGN-only цена да не се конвертира автоматично, а да остане `non_eur_only` с EUR numeric value null — в съответствие с проектното правило за EUR сравнения.
- „Чиста площ“ без изрично ЧЗП да се мапва само при достатъчен контекст; иначе `needs_review`.
- „Площ“ и „Квадратура“ без контекст да останат неуточнени.
- Да се пазят множество area observations, вместо да се насилва една стойност в legacy `Площ_квм`.
- Legacy CSV и REMI mapping да останат непроменени до отделно одобрение.

## 5. Проверки и резултати

- Прочетени са `AGENTS.md` и предходният общ одит; проверено е текущото състояние на branch/PR.
- Създадената schema е повторно прочетена от GitHub; проверени са наличието на общ обхват за трите сайта, `on_request`, ЧЗП, ЗП, РЗП, `non_eur_only` и изричното запазване на production CSV схемата.
- Тестове/линтери: NOT RUN — няма кодова промяна и не е поискано изпълнение на parser тестове.
- Live HTML validation на OLX/imot.bg: NOT RUN — извън този етап; aliases са маркирани provisional.
- Production scraping workflow: NOT RUN.
- Локално git status/работно дърво: NOT AVAILABLE през използвания connector.

## 6. Git и PR

- Commit за започване на отчета: `541020154944fa7103b529d2eacbc98a78b2e8e7`.
- Commit за спецификацията: `1669c342889b4187d42ad804da96ad21f27c118b`.
- Activity Log commit: ще бъде записан отделно.
- Branch остава `fix/alo-new-listing-layout`; нов branch не е създаван.
- PR #9 остава open/Draft и не е merge-нат.

## 7. Финален статус

**COMPLETED — спецификацията на общия речник и canonical schema е създадена и проверена като документ.** Това не означава, че нормализацията е внедрена или че всички aliases са live-валидирани. Следва да се потвърдят петте решения в раздел 4 и отделно да се разреши етапът за live HTML валидация/implementation planning.
