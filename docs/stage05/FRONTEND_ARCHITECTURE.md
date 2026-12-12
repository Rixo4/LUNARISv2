# LUNARIS V3.1 — Stage 05A–05C Frontend Architecture (`LUNARIS COMMAND`)

## Overview
- **Application Package:** `frontend/` (`lunaris-command-frontend@3.1.0`)
- **Active Branch:** `feature/stage05-command` (branched cleanly from Stage 04F backend commit `e68a8c0`)
- **Framework Stack:** Next.js App Router (`^15.2.4`, observed build `15.5.29`), React `^19.0.0`, TypeScript `^5.7.3`, Tailwind CSS `^4.0.9`, CesiumJS `^1.126.0`, Zustand `^5.0.3`, TanStack Query `^5.66.0`, Recharts `^2.15.1`, Motion `^12.4.7`, Lucide React `^0.475.0`.
- **Execution Separation:** The Next.js frontend is strictly a presentation, visualization, and lunar coordinate transformation client. Authoritative detection inference, geospatial registration, physical boulder measurement, hazard classification, detectability screening, and mission compatibility remain inside the Stage 04 FastAPI backend (`http://127.0.0.1:8000`) backed by Stage 03 `LunarisScienceEngine`.

## Directory & Module Layout
- `frontend/app/layout.tsx`: Root shell mounting `LunarisQueryProvider`, offline Fontsource CSS, dark theme default (`data-theme="dark"`), and accessible page metadata.
- `frontend/app/globals.css`: Dark/light CSS custom properties, offline `@fontsource/space-grotesk`, `@fontsource/inter`, and `@fontsource/jetbrains-mono` typography imports, `tabular-nums`, `prefers-reduced-motion` safeguards, and `.nodata-pattern` styling.
- `frontend/app/icon.svg`: Inline lunar SVG icon preventing favicon 404 responses during offline runtime.
- `frontend/app/page.tsx`: Lightweight Entry Experience presenting LUNARIS V3.1 identity, backend `/health` + `/ready` + G1/G2 gate bar, real offline Apollo 17 preview asset (`public/assets/apollo17-preview.png`, `214,276` bytes generated from `scientific_data/sample_regions/apollo17/imagery/orthomosaic.tif`), **Open Apollo 17 Demonstration**, and **Open Mission Workspace** actions.
- `frontend/app/workspace/page.tsx`: Four-zone lunar mission-control workstation (`Top Command Bar`, `Left Workspace & Layers Drawer`, `Central Dominant Viewport`, `Right Scientific Intelligence Panel`, `Bottom Status & Hazard Legend Bar`).
- `frontend/types/lunaris.ts`: Strong TypeScript contracts synchronized with frozen Stage 04 OpenAPI contracts (`docs/stage04/types.ts` + runtime GeoJSON `FeatureCollection` shape from `/v1/analyses/{id}/boulders/spatial`).
- `frontend/lib/api/client.ts`: `LunarisApiClient` + `LunarisApiError` with request correlation headers (`X-Request-ID`), configurable timeout, automatic idempotent GET retries, Bearer token support, and safe tile/preview URL builders.
- `frontend/lib/api/queryClient.tsx`: `LunarisQueryProvider` configuring TanStack Query defaults cleanly (`retry: 1`, `staleTime: 15_000`, `refetchOnWindowFocus: false`).
- `frontend/hooks/useLunarisQueries.ts`: Server-state hooks (`useHealthQuery`, `useReadinessQuery`, `useModelsQuery`, `useDatasetsQuery`, `useAnalysesQuery`, `useAnalysisDetailQuery`, `useAnalysisStatusQuery`, `useLayersQuery`, `useHazardSummaryQuery`, `useEvidenceSummaryQuery`, `useBoulderSpatialQuery`, `useBoulderDetailQuery`, `useHazardRecalculateMutation`, `useMissionAssessMutation`, `usePointInspectMutation`, `useUploadDatasetMutation`).
- `frontend/stores/workspaceStore.ts`: Zustand UI store (`persist` middleware keeping active selections, panel collapse states, layer visibility & opacity, hazard threshold draft, mission profile draft, and theme cleanly separated from server responses).
- `frontend/lib/lunar/coordinates.ts`: Spherical Moon `IAU_2015:30100` (`R = 1,737,400.0 m`) transformation utilities (pixel <-> projected equirectangular <-> lunar lon/lat <-> Cartesian3, geodesic surface distance, antimeridian unwrapping).
- `frontend/components/viewer/`:
  - `CesiumDynamicHost.tsx`: SSR-disabled (`ssr: false`) client boundary for CesiumJS.
  - `LunarCesiumViewer.tsx`: Offline script/CSS loader (`/cesium/Cesium.js`, `/cesium/Widgets/widgets.css`) attaching `MOON_ELLIPSOID` (`R = 1,737,400 m`), Discovery vs Exploration HUD, registered overlays, flat georeferenced boulder outlines/centroids (`height = 0.4 m` surface cling only), and camera presets.
  - `Regional2DCanvas.tsx`: High-precision 2D inspection canvas with seamless preview + `lunaris-local-pyramid-v1` tile compositing, pixel-space boulder polygon rendering & hit-testing, true lunar metric scale bar, and image-local Tier B mode.
- `frontend/components/layers/LayerManagerPanel.tsx`, `components/hazards/HazardControlsPanel.tsx`, `components/scientific/` (`BoulderInspector.tsx`, `CellInspectorPanel.tsx`, `MissionCompatibilityPanel.tsx`, `ProvenanceAndEvidenceCard.tsx`), `components/datasets/DatasetUploadModal.tsx`, `components/feedback/ConnectionAndGateBar.tsx`, `components/ui/Primitives.tsx`.

## Client-State vs Server-State Boundary
- **Server-state (TanStack Query):** Analysis manifests, `19`-layer registry descriptors, `/boulders/spatial` GeoJSON features, boulder measurement details, hazard area statistics, mission compatibility assessments, and point inspections live strictly in TanStack Query and automatically invalidate upon hazard recalculation or new analysis selection.
- **Debounced / Cancellation Guard:** `useHazardRecalculateMutation` maintains a monotonic request sequence counter and per-request `AbortController` so rapid threshold slider submissions abort stale in-flight requests cleanly and never revert newer results.

## Production Build & Offline Packaging
- `frontend/scripts/sync-cesium-assets.mjs` copies `Cesium.js`, `Workers`, `Assets`, `Widgets`, and `ThirdParty` from `node_modules/cesium/Build/Cesium/` into `frontend/public/cesium/` (gitignored, regenerated cleanly by `npm run build` or `npm run sync:cesium`).
- Verified Next.js `15.5.29` build output (`npm run build`):
  - `/`: `3.22 kB` (`138 kB` First Load JS)
  - `/workspace`: `127 kB` (`261 kB` First Load JS; CesiumJS loads lazily via `/cesium/Cesium.js` without Next webpack bundle bloat or chunk errors)
  - Shared bundle: `103 kB`
