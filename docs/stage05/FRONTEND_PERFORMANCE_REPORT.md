# LUNARIS V3.1 — Frontend Build & Browser Performance Report

All metrics below are directly measured from the production build (`npm run build` / Next.js `15.5.29`) and headless Chrome E2E verification (`frontend/tests/e2e_browser_verify.mjs`) at `1440x900` viewport against the live local offline Stage 04F backend (`http://127.0.0.1:8000`).

## Production Build Footprint (`next build`)
| Route / Artifact | Route Size | First Load JS | Notes |
| --- | --- | --- | --- |
| `/` (Entry Screen) | `3.22 kB` | `138 kB` | Pre-rendered static entry screen |
| `/workspace` | `127 kB` | `261 kB` | Full mission workspace; CesiumJS loaded asynchronously via `/cesium/Cesium.js` |
| `/icon.svg` | `0 B` | `0 B` | Offline favicon asset |
| Shared Bundle | `—` | `103 kB` | Next.js + React `19.0.0` shared runtime |

## Headless Chrome Live Performance Metrics (`stage05_browser_metrics.json`)
- **Viewport:** `1440 x 900` (headless Chrome via Playwright `1.50.1` with SwiftShader WebGL)
- **Entry page `/` initial ready load (`API READY`):** `4,267 ms`
- **Entry -> Workspace interactive transition (`237` Apollo 17 boulders + Cesium Moon canvas initialized):** `7,295 ms`
- **3D Lunar Globe -> 2D Regional Canvas switch (`scale bar` & tiles visible):** `2,416 ms`
- **Boulder inspection selection (`orthomosaic_b0001` detail fetch + panel render):** `427 ms`
- **Terrain Slope layer toggle & opacity slider reveal:** `678 ms`
- **Dynamic Hazard recalculation UI round-trip (`Version h2 -> h3`, backend cache hit):** `492 ms` (backend timing `229.6 ms` reported inside summary card)
- **Measured Browser Heap:** `33.1 MiB` used JS heap (`65.8 MiB` total JS heap)
- **Console Errors:** `0`
- **Failed HTTP Responses (`>= 400`):** `0`
- **External Network Requests:** `0` (`zeroExternalRequestsOffline: true`)

## Performance Design Safeguards Verified
- `Cesium.js` loaded natively via prebuilt `/cesium/Cesium.js` outside Next webpack chunk splitting, preventing bundle bloat and template-escape errors while retaining fast `/workspace` JS hydration (`261 kB`).
- Opacity sliders mutate `ImageryLayer.alpha` or Canvas `globalAlpha` directly without re-downloading raster tiles.
- Simplified boulder polygon geometries (`geometry_mode=simplified`, `simplify_tolerance_px=1.5`) serve `237` overlays in a single lightweight GeoJSON `FeatureCollection` call while `GET /v1/analyses/{id}/boulders/{boulder_id}` supplies authoritative metrics on selection.
