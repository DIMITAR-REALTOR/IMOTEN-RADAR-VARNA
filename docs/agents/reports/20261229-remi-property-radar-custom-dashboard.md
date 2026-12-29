# REMI Property Radar — Custom Dashboard

## Scope

Implement dashboard customization stages 1–5 in the existing static radar, align the visual identity with REMI AI, and improve listing sort controls without redesigning the listing table.

## Implemented

- Added repository-owned defaults in `data/radar_dashboard_config.json`: brand identity, dashboard sections, metric definitions, default visibility, default section order and default listing sort.
- Updated `scripts/build_radar.py` to embed the repository configuration into the generated dashboard HTML.
- Updated `scripts/radar_shell.html` with:
  - REMI Property Radar | Varna branding and the existing REMI mark asset.
  - REMI visual palette: Deep Navy `#0F2847`, Matte Gold `#D4AF37`, Platinum Gray `#B8B8B8`; Montserrat headings and Roboto body text.
  - Settings panel to show/hide analytics sections and individual overview/quick-stat cards.
  - Up/down controls to reorder dashboard sections.
  - Reset-to-project-defaults action.
  - Browser-local overrides for the current static version; project defaults remain in the repository and can be migrated to REMI profile preferences later.
  - Listing sort selector: newest/oldest, price ascending/descending, €/m² ascending/descending, area, urgent, deal score, reduction, time on market and scan frequency.
  - Safer mixed numeric/text sorting and consistent null-last behavior.
- Existing listing table markup, columns, images, filters, listing actions, and pagination were left in place. The sort selector is outside the table.

## Persistence model

The default configuration is version-controlled in the repository. A static browser page cannot securely write arbitrary user preferences back into GitHub, so live changes are kept in browser localStorage for this interim phase. The config is intentionally structured so per-user preferences can later be moved to REMI profile storage.

## Not changed

- Scraper source scopes or scrape workflows.
- Listing data, snapshots, history or Supabase.
- Listing table structure, photo markup, columns, existing filters, listing links/actions or pagination.

## Validation

- Static repository review performed for the changed HTML, generator and configuration.
- The builder now requires `data/radar_dashboard_config.json` and embeds it at generation time.
- Python tests and a live browser run were not executed in this environment. Verify the generated `docs/index.html` in GitHub Actions/Pages before merging.
- No live scrape or REMI import was started.
