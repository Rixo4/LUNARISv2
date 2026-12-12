# LUNARIS V3.1 — Lunar Coordinate Validation Report

## Scope & Test Suite
Verified spherical Moon coordinate math in `frontend/lib/lunar/coordinates.ts` against `scientific_data/sample_regions/apollo17/metadata.json` (`IAU_2015:30100`, `R = 1,737,400.0 m`, `Central_Meridian = 180.0`, `Standard_Parallel_1 = 20.0`, projected bounds `[-4252458.0, 612000.0, -4251954.0, 612504.0]` m, geographic bounds `[30.762821, 20.182466, 30.780508, 20.199087]` deg).

## Implemented Mathematical Primitives (`frontend/lib/lunar/coordinates.ts`)
1. `normalizeLonEast180(lonDeg)` / `normalizeLonEast360(lonDeg)`: Wraps East-positive longitudes cleanly to `[-180, 180)` and `[0, 360)`.
2. `lonLatToProjectedEquirectangular(lonDeg, latDeg, spec)` and `projectedEquirectangularToLonLat(xM, yM, spec)`: Spherical Moon Equirectangular forward/inverse projection (`R = 1,737,400 m`, `lat_ts = 20 deg`, `lon_0 = 180 deg`).
3. `pixelToProjectedCorner(...)`: Maps image corner pixel coordinates `(pxX, pxY)` cleanly onto projected metric `(xM, yM)` bounds.
4. `lunarLonLatToCartesian3(...)` & `cartesian3ToLunarLonLat(...)`: Converts spherical lunar coordinates `(lon, lat, heightM)` <-> 3D Moon-centered Cartesian `(X, Y, Z)` on `R = 1,737,400 m`.
5. `lunarGeodesicDistanceM(...)`: Computes true spherical Moon Haversine surface distance rather than Euclidean plane or Earth WGS84 ellipsoidal formulas.
6. `unwrapAntimeridianRingLonLat(...)`: Continuity unwrapping for polygon geometries straddling `+180 / -180` deg East longitude.

## Observed Automated Validation Results (`frontend/tests/lunarCoordinates.test.ts` — 5/5 Passed)
Executed via `npm run test:unit` (Vitest `v3.2.7`):
- **Longitude normalization & antimeridian wrap:** Verified exact normalization at `0`, `180`, `-180`, `359.5`, `-181`, and `540` deg.
- **Apollo 17 center projected-to-geographic round-trip:** Projected center `(-4252206.0, 612252.0)` m converted to `(30.771665 deg E, 20.190777 deg N)` within tolerance against Apollo 17 metadata, and inverse round-trip returned within `< 1e-6 m`.
- **Pixel-to-lunar round-trip error:** `840x840` px center `(420, 420)` mapped cleanly into Apollo 17 geographic extent (`[30.762821..30.780508] deg E`, `[20.182466..20.199087] deg N`) with `< 0.001 m` inverse error.
- **Spherical Moon Cartesian3 round-trip:** Confirmed surface radius `||(X,Y,Z)|| == 1,737,400.0 m` (`tolerance < 1e-3 m`) and verified against WGS84 drift (> 4.7 million metres radius error on Earth ellipsoid).
- **Antimeridian polygon unwrapping:** Verified polygon ring `[[179.9, 10], [-179.9, 10], ...]` unwraps cleanly across `180 deg E` without `359.8 deg` longitudinal span spikes.
