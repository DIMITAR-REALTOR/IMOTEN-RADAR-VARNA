# ALO 17-category live validation — execution report

- Task ID: ALO-17CAT-20261225
- Agent identity: ChatGPT / GitHub connector (declared execution identity; not independently authenticated)
- Started at: 2026-12-25T14:38:00Z
- Status: IN PROGRESS (live 17-category validation still running)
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

## Initial status

- Unit tests: PASS in run 51802978126 on head ce4d7078078852f887ec78137ae9039ad531adef (10 test methods in tests/test_alo_parser.py).
- Live checks across all 17 categories: IN PROGRESS. Current run 51802978126; live job 160150521097. A second run on the same corrected 17-category script (51802876867, live job 160150275501) was also observed in progress. No final category counts are available yet.
- Production missing-price/parse-error report end-to-end: NOT RUN. Static inspection confirms scrape_alo increments sites.alo.bg.missing_price when Цена is absent and calls record_parse_error for an unparseable present price; record_parse_error increments site/pass parse_errors. A full production report runtime scenario has not been executed.
- Seller classification ground-truth verification: PARTIAL/NOT VERIFIED. Aggregate classifier counts will be collected by the live run, but no user-supplied known-owner/agency/investor examples were provided to establish false-positive/false-negative correctness.
- Final status: IN PROGRESS — NOT READY FOR MERGE. The live 17-category run is still in progress, production ALO passes omit two sale categories, and seller ground-truth plus production report counter tests remain incomplete.