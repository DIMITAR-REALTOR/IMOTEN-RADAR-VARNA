# ALO parser — governance and validation follow-up

- Task ID: `20261225-alo-validation-followup`
- Agent/tool: ChatGPT via GitHub repository integration (declared tool identity; not independently verified)
- Date: 2026-12-25
- Start/end UTC: exact execution timestamps were not exposed by the repository interface; not fabricated.
- Repository: `DIMITAR-REALTOR/IMOTEN-RADAR-VARNA`
- Branch: `fix/alo-new-listing-layout`
- PR: [#9](https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/pull/9)
- Base: `main`
- Scope: add scraper-specific agent governance and establish isolated execution of the existing ALO parser unit tests; inspect the five outstanding validation items. No scraper-function, scraper-data, or REMI changes authorized or made.

## Initial state and evidence

- PR #9 was open, Draft, and not merged.
- Reviewed PR head before this follow-up: `d74396fdfcbe1bf47b57f70d6ec4125e1d8a6edd`.
- Recursive repository tree had no `AGENTS.md` in the branch or `main`.
- Existing `tests/test_alo_parser.py` contains 10 test methods. It uses fake DOM objects; it is not a real ALO HTML fixture.
- No committed ALO HTML fixture was found.
- The existing `.github/workflows/scraper.yml` runs imot.bg and ALO together, then has jobs for checkpoint archival, merge/publish, dashboard generation, repository data writes, and REMI sync. It is not safe to use for parser-only validation.

## Changes made

1. `AGENTS.md` — created at repository root. It adapts the REMI governance pattern to the scraper: mandatory audit reports, Git discipline, source-specific parsing, phone and data provenance, seller classification, price/area normalization, safe staging, test evidence, and merge readiness.
2. `.github/workflows/alo-parser-tests.yml` — created an isolated workflow that installs the existing requirements and runs only `python -m unittest discover -s tests -p "test_alo_parser.py" -v`. It has no scraping, data publication, history archive, or REMI sync steps. It runs on pushes to this PR branch and relevant pull requests.
3. No changes were made to `scraper.py`, `scraper_safety.py`, any scraper functions, listing data, CSV/history/checkpoints, REMI code/data, or the existing daily scraper workflow.

## Five outstanding checks

| # | Check | Status | Evidence / reason |
|---|---|---|---|
| 1 | Execute unit tests | `IN PROGRESS — NOT YET VERIFIED` | Isolated GitHub Actions run created: [run 51790481626](https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/actions/runs/51790481626). Last observed state was `in_progress`; test step had not yet reported a result. No pass/fail claim is made. |
| 2 | Validate new selectors against real HTML | `PARTIAL` | New selector strings and parser code were reviewed. No real ALO HTML fixture is present in the branch, so real-HTML selector validation is not established. |
| 3 | Validate seller classification with real examples | `NOT VERIFIED` | Existing tests cover synthetic owner, company/builder and unidentified examples. No traceable real ALO card examples were available. |
| 4 | Validate price, area and property types | `PARTIAL / NOT VERIFIED END-TO-END` | Existing synthetic tests cover new-layout price extraction and area extraction. They do not establish end-to-end parsing of price, area and property type from real cards. |
| 5 | Validate missing-price and parse-error reporting | `NOT VERIFIED` | Source logic was inspected: absent price increments `missing_price`; present but unparseable price records a parse error except recognized negotiation/request phrases. No executed report output or focused counter tests establish the behavior. |

## Safety and execution limits

- The existing daily workflow was not started.
- No live ALO crawl was run. The current `scrape_alo()` opens a detail page for every card to obtain the phone and possibly area; there is no existing switch to disable that behavior. A live run would therefore exceed a card-only validation and collect phone data. Adding such a switch would modify scraper behavior, which is outside the explicitly authorized change scope.
- The repository integration can read and write GitHub files and inspect Actions runs, but it does not provide direct shell execution. The isolated unit-test workflow is the safe way to obtain an executable test result without running the daily scraper.
- The unit-test workflow's latest observed status was still `in_progress`. Its final conclusion must be checked before PR #9 can be considered merge-ready.

## Final status

`PARTIAL — NOT READY FOR MERGE`.

The scraper-specific `AGENTS.md` and isolated unit-test workflow are committed to the existing PR branch. The five checks are not all complete. In particular, real HTML, real seller examples, end-to-end field extraction, and report-counter execution remain unverified. No scraper functions, listing information, REMI components, production data, or main branch files were changed. PR #9 remains unmerged and Draft.

## Required next actions

1. Confirm the result of Actions run 51790481626.
2. Obtain a real ALO results-page HTML sample or perform a separately approved, card-only live validation that does not open detail pages or reveal phones.
3. Use those real cards to validate selectors, seller labels, normalized price/area/type and missing-price/error counters.
4. Only after all required checks pass, update the PR description and report, then mark the PR ready for review. Merge remains subject to explicit user approval.
