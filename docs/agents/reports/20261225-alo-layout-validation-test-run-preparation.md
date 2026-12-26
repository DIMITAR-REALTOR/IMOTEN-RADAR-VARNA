# ALO new listing layout — validation status and safe test-run preparation

- Date: 2026-12-25
- PR: #9 — https://github.com/DIMITAR-REALTOR/IMOTEN-RADAR-VARNA/pull/9
- Branch: `fix/alo-new-listing-layout`
- Reviewed head: `8ea2cfe9522bb267ea0c05b1759289098d7b433e`
- Base: `main`
- Scope: validation and preparation only; no merge, no production scrape, no REMI sync.

## Repository instructions

A recursive Git tree inspection of both `fix/alo-new-listing-layout` and `main` found no `AGENTS.md` at any path. Therefore there are no repository AGENTS.md instructions available to follow in either ref. Existing `docs/agents/ACTIVITY_LOG.md` and report conventions were preserved; no existing report was edited.

## Findings from source review

1. The PR contains `tests/test_alo_parser.py`. The file has **10** test methods, while the PR description says 9.
2. The tests use fake DOM elements. They cover new parameter extraction, old-layout fallback, publisher freshness labels, seller classification and investor tagging. They do not use a saved real ALO HTML fixture.
3. The recursive tree contains no ALO HTML fixture. The PR body says selectors were compared with uploaded real HTML, but that source HTML is not present in the branch, so this comparison cannot be independently repeated from the repository.
4. The ALO parser reads the new/old card selectors, title, publisher, location, price, price per square metre, property type, area, description and image. It opens each listing detail page to look for missing area and reveal a phone number.
5. The missing-price counter is incremented only when the price parameter is absent. A present but unparseable price is counted as a parse error, except recognized negotiation/request phrases.
6. Seller classification currently treats company-name signals or `INVESTOR_RE` text signals as `агенция`; it assigns `частно лице` only from `ALO_PRIVATE_RE` matches in listing text. A publisher label explicitly saying “частно лице” is not currently a dedicated positive signal. This needs validation against real ALO cards before considering classification reliable.
7. Investor tagging is a separate heuristic in `От_инвеститор`; it must not be presented as a verified seller category.

## Requested checks — execution status

| Check | Status | Evidence / limitation |
|---|---|---|
| Execute unit tests | NOT EXECUTED | The available GitHub connection can read repository content and metadata but does not provide a shell/test execution or workflow-dispatch action. No successful test run is claimed. |
| Validate selectors against real HTML | PARTIAL | Source selectors reviewed; no real ALO HTML fixture is committed in the branch. |
| Validate seller classification with real examples | NOT VERIFIED | Synthetic unit cases exist; real publisher/description examples are absent. |
| Validate price, area and property type extraction | PARTIAL | Synthetic tests cover price and area only. No end-to-end card fixture verifies all fields together. |
| Validate missing-price and parse-error reporting | NOT VERIFIED | Logic inspected; no executed report output or test coverage found for the counter/error split. |
| Run a real ALO test crawl | NOT RUN | The existing `.github/workflows/scraper.yml` is not a safe ALO-only test entry point: its workflow includes staging scrape jobs followed by merge/publish, repository data writes, and REMI synchronization. It must not be dispatched for this validation. |

## Safe test-crawl design

A separate test-only execution path is required. It must:

- Run from `fix/alo-new-listing-layout`, pinned to the reviewed branch head.
- Enable only ALO (`SCRAPE_ALO=1`, `SCRAPE_IMOT=0`, `SCRAPE_OLX=0`).
- Limit the crawl to one results page per ALO category/pass.
- Write CSV, JSON report, HTML and screenshots only to a temporary staging directory.
- Keep the detail-page phone-reveal behavior disabled for this validation unless explicitly required; the primary purpose is validating card parsing and extracted fields.
- Upload outputs as short-retention workflow artifacts only.
- Not run `scripts/merge_scrape_partitions.py`, `scripts/build_radar.py`, `scripts/sync_to_remi.py`, git add/commit/push, history archival, or any production publication.
- Assert that the output contains expected columns and report per-pass: cards seen, rows parsed, missing prices, parse errors, seller classifications, unidentified sellers, missing areas/types, and sample normalized values.
- Preserve the existing daily workflow unchanged.

## Current conclusion

PR #9 is not validated for completion. The unit tests, real-HTML verification, report-counter verification and live ALO test crawl remain unexecuted. The existing daily workflow is unsafe for this test because it continues into publication and REMI synchronization.

No code, workflow, scraper data, production data, or REMI data was changed in this validation pass. PR #9 remains open and Draft; no merge was performed.

## Required next action

A test-only workflow must be added to this same PR branch, after the repository's intended agent instructions are supplied or restored. It should then run the checks above and upload isolated artifacts for review. The daily scraper workflow must not be used as a substitute.
