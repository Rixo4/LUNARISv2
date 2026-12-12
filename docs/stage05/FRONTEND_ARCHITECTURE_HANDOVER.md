# LUNARIS V3.1 — Stage 05 Frontend Architecture Handover (`LUNARIS CONTROL`)

> [!IMPORTANT]
> Stage 04E (`LUNARIS SHIELD`) and Stage 04F (`LUNARIS CORE READY`) are complete and verified at the backend contract boundary (`52` OpenAPI paths, `33` schemas). Stage 05 UI implementation has **not** begun yet; these documents define the authoritative handover contract for building `frontend/` cleanly against `http://127.0.0.1:8000`.

## Target Technology Stack & Core Rules
- **Recommended Stack:** Next.js App Router (TypeScript strict), Tailwind CSS, TanStack Query, Deck.gl / MapLibre (2D orthomosaic + metric tile mode) paired with CesiumJS (lunar globe mode with custom spherical Moon ellipsoid `R = 1,737,400 m` — never WGS84!).
- **Zero Client-Side Scientific Invention:** Never compute boulder areas, hazard thresholds, probabilities, or solar height inversions in browser JS. Always consume `/v1/analyses/{id}/*` endpoints and preserve returned `null` values explicitly (`"Height unavailable — solar geometry missing"`).
- **Direct OpenAPI Consumption:** Copy/import [`docs/stage04/types.ts`](file:///C:/FILES/LUNARIS/docs/stage04/types.ts) and generate client hooks directly from [`docs/stage04/openapi.json`](file:///C:/FILES/LUNARIS/docs/stage04/openapi.json).
- **Mandatory Scientific Gate Banners:** Read `g1_detector_passed` and `g2_scientific_release_passed` from `/ready` and model/analysis metadata; render non-dismissible provisional disclaimer while either gate is `false`.

