# LUNARIS V3.1 — Lunar Viewer Implementation (`LUNARIS ORBIT`)

## Client-Only Offline CesiumJS Architecture
- **Dynamic SSR Guard:** `CesiumDynamicHost.tsx` wraps `LunarCesiumViewer.tsx` with `next/dynamic(..., { ssr: false })` so static page generation (`next build`) never invokes browser WebGL/DOM globals.
- **Bundling & Runtime Strategy:** Rather than letting Next.js webpack bundle `node_modules/cesium` ESM chunks (which triggered template-string octal escape and chunk-load failures in webpack), `LunarCesiumViewer.tsx` imports only compile-time types (`import type * as CesiumNS from "cesium"`) and injects prebuilt `/cesium/Cesium.js` + `/cesium/Widgets/widgets.css` via `ensureCesiumLoaded()` with `window.CESIUM_BASE_URL = "/cesium"`.
- **Zero Internet / Zero Cesium Ion Runtime:** `Cesium.Ion.defaultAccessToken = ""`, `skyBox: false`, `skyAtmosphere: false`, `baseLayer: false`. A deterministic procedural graticule canvas (`createNeutralLunarBaseCanvas()`) supplies offline global sphere context. Verified **0 external network requests** in headless Chrome.

## Spherical Moon Reference System
Inside `LunarCesiumViewer.tsx`, every globe, projection, camera transform, imagery rectangle, polygon hierarchy, and point entity uses:
```ts
const MOON_ELLIPSOID = new Cesium.Ellipsoid(1_737_400.0, 1_737_400.0, 1_737_400.0);
```
Paired with `new Cesium.GeographicProjection(MOON_ELLIPSOID)` and `MOON_ELLIPSOID.cartesianToCartographic(...)` normalized to East-positive `[-180, 180)` longitude. Earth `WGS84` and Web Mercator (`EPSG:3857`) are never instantiated.

## Discovery Mode vs Exploration Mode
- **Discovery Mode (`globeMode = "discovery"`):** Neutral offline spherical Moon canvas with verified regional raster overlays and boulder footprints positioned precisely at `30.771665 deg E, 20.190777 deg N`.
- **Exploration Mode (`globeMode = "exploration"`):** Switches regional framing context while preserving all loaded overlays/data without AI re-runs, and explicitly displays the offline notice when a global Moon WAC/LRO tile token is unconfigured locally.

## Flat Boulder Footprints (`height = null` Integrity)
- Mapped boulder polygons (`Cesium.Cartesian3.fromDegreesArray(flatLonLat, MOON_ELLIPSOID)`) render as thin surface-hugging footprints (`height: 0.4 m` solely to prevent z-fighting with imagery textures) with gold/white/cyan outlines — never extruded 3D boxes or synthetic `extrudedHeight` bars, preserving scientific honesty where Stage 03E height estimates are `null`.

## 2D Regional Inspection Canvas (`Regional2DCanvas.tsx`)
- Renders registered raster layers strictly in image pixel space aligned to native raster resolution (`840x840` px at `0.60 m/px` for Apollo 17) with pan, zoom-to-cursor, `Fit AOI` reset, crisp nearest-neighbor (`imageSmoothingEnabled = false`) rendering for categorical/bitmask rasters (`hazard_classification`, `observation_coverage`, `unknown_reason_mask`, etc.), and smooth preview-under-pyramid compositing from `lunaris-local-pyramid-v1`.
- Draws `polygon_px` / projected equirectangular polygons & centroids cleanly and hit-tests click coordinates with exact ray/point-in-polygon checks before falling back to terrain `/layers/{layer_id}/inspect`.
- Enforces automatic `regional2d` fallback whenever `datasetMeta.coordinate_system_mode === "image_local"` (Tier B non-georeferenced imagery), disabling Earth/Moon 3D placement rather than fabricating coordinates.
