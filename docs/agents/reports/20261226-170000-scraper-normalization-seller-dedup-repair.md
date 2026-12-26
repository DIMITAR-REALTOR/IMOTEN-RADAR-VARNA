# Repair: canonical normalization, seller scope and safe deduplication

- Task ID: IRV-REPAIR-20261226-01
- Agent/tool identity: ChatGPT via GitHub connector (declared tool identity; not independently authenticated)
- Start (UTC): 2026-12-26T17:00:00Z (approximate session start; exact tool timestamp unavailable)
- Requested task: implement EUR-only price normalization, canonical area handling, safe duplicate rules, and source-specific seller classification.
- Business rules confirmed by user:
  - OLX and ALO: private-person listings only.
  - imot.bg: private persons, agencies, and builders/investors in one combined seller category; exclude banks and bailiffs (ЧСИ).
  - EUR only; never convert BGN.
  - Deduplicate only exact same URL, or identical price plus fully identical description. Never deduplicate by phone/area or description prefix.
- Repository: DIMITAR-REALTOR/IMOTEN-RADAR-VARNA
- Working branch: fix/alo-new-listing-layout
- Initial HEAD: 50800542f38c0e518506f475b32a651eac3992f0 (from immediately preceding verified session; remote revalidation pending)
- Governance: AGENTS.md read. CONTEXT.md and canonical schema reviewed. REPORT_TEMPLATE.md is absent at docs/agents/REPORT_TEMPLATE.md; using AGENTS.md section 3.
- Scope planned: source adapters, shared normalization, duplicate merge logic, relevant tests and documentation/report/log only as needed for the approved rules.
- Out of scope: main branch, new branches, branch deletion, force push, merge, production scraping, REMI sync, credentials/secrets, live portal access.
- Environment limitations: GitHub connector permits remote repository file operations; no local worktree, portal credentials, or direct runtime execution is available through this session.
- Initial checks: remote branch/PR/worktree details and all affected files are being revalidated. Tests not yet run.
- Status: IN PROGRESS.
