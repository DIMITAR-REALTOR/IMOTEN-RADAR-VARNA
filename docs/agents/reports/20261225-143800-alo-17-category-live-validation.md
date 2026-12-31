# ALO 17-category live validation — execution report

- Task ID: ALO-17CAT-20261225
- Agent identity: ChatGPT / GitHub connector (declared execution identity; not independently authenticated)
- Started at: 2026-12-25T14:38:00Z
- Status: PARTIAL — live 17-category card validation completed; merge readiness not established
- Repository: DIMITAR-REALTOR/IMOTEN-RADAR-VARNA
- Branch: fix/alo-new-listing-layout
- Initial branch HEAD: 84d8390ada01d9b193e0e11bf978973dbd10b29c
- PR: #9 — https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/pull/9
- Base: main
- PR state before work: open, Draft, not merged; mergeable=true.

## Objective

Extend the existing isolated ALO live card-only validation from one apartment-sale results page to the 17 user-supplied Varna categories: 9 sale categories and 8 rental categories. Validate the existing card selectors and extraction helpers against live result-card DOM, without opening listing detail pages or changing scraper production functions/data.

## Scope authorized

- Existing branch only; no new branch.
- Test-only workflow .github/workflows/alo-parser-tests.yml.
- New report under docs/agents/reports/.
- Append-only update to docs/agents/ACTIVITY_LOG.md.
- Inspect existing workflow run results and test logs.

## Explicitly out of scope

- scraper.py, scraper_safety.py, production scraper functions or selectors.
- CSV, history, checkpoints, listing data or dashboard data.
- REMI code/data, Supabase, production integrations.
- Daily scraper workflow, publishing, archiving, merge/sync.
- PR merge or changing Draft status.
- Imoten Radar dashboard manual-review UI; it is a separate task and is not included in this PR validation.

## Pre-change findings

1. PR #9 head is 84d8390ada01d9b193e0e11bf978973dbd10b29c.
2. Existing test workflow currently inspects only the apartments-for-sale page, despite the now-confirmed 17-category scope.
3. Existing GitHub Actions run 51790987015 completed successfully: ALO parser unit tests and the single-page live card-only validation both succeeded.
4. The live test inspected only one apartment-sale page and found: 30 cards; 30 links; 30 titles; 30 publisher values; 24 price values; 24 valid EUR values; 6 missing price values; 0 unparseable price values; 25 area values; 30 detected property types; seller classes 12 agency and 18 unidentified. No private-person result was observed in this sample. Zero detail pages were opened and no phone reveal was attempted.
5. The negotiation-price regular expression was corrected in the test-only workflow to use a real whitespace expression. The live validator was aligned with production extraction: area uses the production field label Квадратура with title fallback, and type detection does not inject a category hint.
6. docs/agents/REPORT_TEMPLATE.md was not found on the branch; this report uses the mandatory AGENTS.md report structure.

## Implementation completed so far

- Updated .github/workflows/alo-parser-tests.yml to explicitly visit the 17 supplied result URLs: 9 sale categories and 8 rental categories.
- The live validator checks .listvip-item and .listtop-item cards only. It never follows card links, opens detail pages, or reveals phones.
- Per-category aggregate output includes HTTP status, card/link/title/publisher coverage, price presence and EUR parsing, missing/unparseable prices, area/type detection, seller-class counts, and observed parameter-label counts. It excludes listing titles, publisher names, addresses, phone numbers and listing URLs.
- Kept production extraction semantics: price via Цена; area via Квадратура with title fallback; type via the existing detect_type(type_raw + description) call.
- Added push path filters and event-specific concurrency to reduce repeated validation runs triggered by documentation commits and duplicate push/PR events.
- Corrected an intermediate workflow-edit mistake: commit c270aba8... temporarily had an empty category list; its live job (run 51802648286) failed with category_count=0 and total_cards_seen=0. It is explicitly invalid/superseded and is not treated as a site result. The full 17-entry allowlist was restored in commit cb228af077c5a3795a790bdaeae3e4c74e616a62 and verified by reading the committed workflow (9 sale + 8 rent entries).

## Additional production-scope finding

The production ALO_DEAL_PASSES in scraper.py currently lists 7 sale categories and 8 rental categories. The two sale categories absent from production passes are hotels/motels and restaurants. The test workflow includes both user-supplied pages, but no production category list was changed because scraper.py and production functions were explicitly out of scope. This is a separate implementation gap that prevents claiming the scraper currently collects all 17 requested categories.

## Planned implementation

- Replace the one-page URL in the test-only workflow with the complete explicit 17-URL allowlist.
- Visit each results page independently, use only the result-card DOM, and report category-level counts.
- Do not follow listing links, open detail pages, reveal phone numbers, or write application data.
- Keep output aggregate and normalized; do not persist publisher names, listing titles, addresses, phone numbers, or listing URLs in the artifact.
- Correct the raw-regex escaping in the test-only report counter.
- Run the workflow through its existing GitHub Actions push/PR triggers; inspect unit and live job results.
- Append results to Activity Log and update this report with final evidence and limitations.

## Validation criteria

For each category, report cards seen, card links/titles, publisher presence, price field presence/valid EUR/unparseable, area presence, type detection and seller classification counts. A category returning zero cards is inconclusive, not a pass. These card-level observations do not prove detail-page phone extraction or production end-to-end report behavior.

## Environment limitations

The available GitHub connector can read/write repository files and inspect GitHub Actions, but cannot run local shell commands or dispatch/cancel workflows directly. Workflow runs are triggered by commits to this approved branch. Live website access is subject to ALO availability and anti-automation responses.



## Completed live results — run 51802978126

Run URL: https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/actions/runs/51802978126
Artifact: https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/actions/runs/51802978126/artifacts/17855072421

- Unit test job: SUCCESS; 10 test methods.
- Live card-only job: SUCCESS.
- All 17 URLs returned HTTP 200; 0 navigation errors; 0 categories with zero cards.
- 435 cards; 435 card links; 435 titles; 406 publisher values.
- 217 values were extracted by the production Цена lookup and all 217 converted to EUR; 218 cards had no value under that expected label; 0 extracted values were unparseable.
- Area extraction using the production Квадратура lookup with title fallback found 294/435 values.
- Type detection returned a value for 435/435 cards. This measures detection coverage, not semantic correctness.
- Classifier output: 168 agency, 245 unidentified, 22 private-person. These are algorithm outputs, not ground-truth verified labels.
- Detail pages opened: 0. Phone reveal attempts: 0.

### Per-category evidence

| Deal | Category | Cards | Price label found by parser | Area found | Type detected | Seller output (agency / unidentified / private) |
|---|---|---:|---:|---:|---:|---|
| Sale | Apartments/rooms | 30 | 24 | 25 | 30 | 12 / 18 / 0 |
| Sale | Houses/villas | 30 | 29 | 3 | 30 | 8 / 18 / 4 |
| Sale | Shops/offices | 30 | 29 | 30 | 30 | 16 / 13 / 1 |
| Sale | Building plots | 30 | 29 | 30 | 30 | 8 / 19 / 3 |
| Sale | Agricultural land | 15 | 0 | 1 | 15 | 5 / 7 / 3 |
| Sale | Industrial/warehouses | 30 | 29 | 30 | 30 | 19 / 11 / 0 |
| Sale | Garages/parking | 30 | 29 | 30 | 30 | 9 / 19 / 2 |
| Sale | Hotels/motels | 18 | 18 | 6 | 18 | 18 / 0 / 0 |
| Sale | Restaurants | 30 | 30 | 30 | 30 | 18 / 11 / 1 |
| Rent | Apartments | 30 | 0 | 4 | 30 | 1 / 28 / 1 |
| Rent | Houses/villas | 30 | 0 | 2 | 30 | 7 / 23 / 0 |
| Rent | Shops/offices | 30 | 0 | 30 | 30 | 10 / 18 / 2 |
| Rent | Restaurants | 26 | 0 | 26 | 26 | 15 / 10 / 1 |
| Rent | Garages/parking | 30 | 0 | 1 | 30 | 4 / 24 / 2 |
| Rent | Industrial/warehouses | 30 | 0 | 30 | 30 | 8 / 20 / 2 |
| Rent | Hotels/rest stations | 2 | 0 | 2 | 2 | 1 / 1 / 0 |
| Rent | Plots/terrain | 14 | 0 | 14 | 14 | 9 / 5 / 0 |

### Findings requiring production correction (not applied)

1. **Rental price field mismatch:** rental cards expose the label Месечен наем (and rental plots expose Наем/Аренда), while production lookup asks only for Цена. The live test therefore returned 0/192 rental prices under the production lookup, even though rental-specific price labels were present on many cards. This is a parser extraction gap, not proof that all those ads have no price.
2. **Agricultural-land sale price mismatch:** cards expose Цена на имота (14/15) rather than Цена; production lookup returned 0/15 values.
3. **Area label mismatch:** houses and hotels frequently expose РЗП, agricultural land exposes Площ (кв.м), while production lookup asks only for Квадратура then falls back to title. This resulted in low area coverage for sale houses (3/30), sale hotels (6/18), agricultural land (1/15), rental houses (2/30), and rental garages (1/30). The workflow records parameter labels to support this diagnosis.
4. **Production category coverage:** ALO_DEAL_PASSES still omits sale hotels/motels and sale restaurants, although the 17-page validation confirms both URLs are accessible and contain cards.
5. **Seller classification:** 245/435 remain unidentified. No ground-truth sample set was supplied; the counts cannot be treated as proof of classifier correctness.
6. **Production report counters:** static code inspection only. No end-to-end invocation of scrape_alo with missing-price/invalid-price scenarios was run. Live card counts are not the same as production report counters.

The above production gaps were not modified because the authorized scope excluded scraper.py, scraper_safety.py and production functions. Separate explicit authorization is required before changing them.

## Initial status

- Unit tests: PASS in run 51802978126 on head ce4d7078078852f887ec78137ae9039ad531adef (10 test methods in tests/test_alo_parser.py).
- Live checks across all 17 categories: PASS for page access/card selector execution in run 51802978126 (head ce4d7078078852f887ec78137ae9039ad531adef); unit job and live job both completed successfully. 17/17 HTTP 200; 0 page errors; 0 categories with zero cards; 435 cards total; 435 links; 435 titles; 406 publisher values; no detail pages opened and no phone reveal attempted. Artifact: https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/actions/runs/51802978126/artifacts/17855072421.
- Production missing-price/parse-error report end-to-end: NOT RUN. Static inspection confirms scrape_alo increments sites.alo.bg.missing_price when Цена is absent and calls record_parse_error for an unparseable present price; record_parse_error increments site/pass parse_errors. A full production report runtime scenario has not been executed.
- Seller classification ground-truth verification: NOT VERIFIED. Aggregate classifier output across 435 cards: 168 agency, 245 unidentified, 22 private-person. No user-supplied known-owner/agency/investor examples were provided to establish false-positive/false-negative correctness.
- Final status: PARTIAL — NOT READY FOR MERGE. The 17-page card-only check passed, but live extraction exposed price/area label mismatches; production ALO passes omit two sale categories; seller ground-truth and production report counter tests remain incomplete.