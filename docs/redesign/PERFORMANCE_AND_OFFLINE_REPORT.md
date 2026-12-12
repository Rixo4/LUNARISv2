# Performance and Offline Operation Report

## Offline Asset & Network Verification
- **Playwright Network Audit (`verify_ui07_10.mjs`):** `externalRequestCount: 0` across all 45 screenshot transitions (all requests strictly `127.0.0.1:3000` or `127.0.0.1:8000`).
- **Fonts & Cesium:** Bundled locally (`@fontsource/{space-grotesk,inter,jetbrains-mono}` and `scripts/sync-cesium-assets.mjs` -> `public/cesium`).

## Production Build Footprint (`next build`)
- `14/14` routes compiled and statically prerendered cleanly.
- Shared First Load JS: `103 kB`.
- Route-specific First Load JS ranges from `192 kB` (`/settings`) / `193 kB` (`/`) / `194 kB` (`/reports`) / `197 kB` (`/analysis`) / `201 kB` (`/verification`) / `211 kB` (`/explorer`) up to `314–317 kB` (`/mission`, `/hazards`, `/simulation`) and `356 kB` (`/workspace`).
- Query gating via `isCompleted` prevents `409 Conflict` polling on incomplete analyses.
