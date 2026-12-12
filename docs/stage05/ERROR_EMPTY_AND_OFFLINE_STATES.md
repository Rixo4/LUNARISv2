# LUNARIS V3.1 — Stage 05 Error, Empty & Offline State Handling

| HTTP / State | Condition | Required Stage 05 UI Behavior |
|---|---|---|
| `200` with `availability_status="MISSING_REQUIRED_DATA"` | Tier B image without DEM or solar geometry missing (`shadow_photometry`, `terrain_slope`, `dem_elevation`) | Disable height/slope layer controls; display explicit badge `"Unavailable (no DEM / solar geometry)"` instead of zeros. |
| `401` / `403` | Auth required / insufficient RBAC role (`VIEWER` attempting `recalculate` or `REVIEWER` attempting `restore`) | Redirect cleanly to Supabase sign-in or show role-permission explanation banner without losing local map state. |
| `409` (`Concurrent revision conflict`) | Stale `expected_parent_revision_id` during human review or pending untrained model `E01`/`E05` | Refresh `/revisions` timeline cleanly or show `"Pending GPU training"` badge. |
| `413` / `422` | Upload exceeds `64 MiB` / `8192 px` / `8 bands`, Tier C `.img/.cub`, `NaN` float, or `> 512` polygon vertices | Surface exact server `detail` error banner verbatim (including ISIS3 conversion steps for Tier C). |
| `429` | Queue saturation (`MAX_PENDING_JOBS`) or rate limit | Show retry-after countdown without losing form inputs. |
| **Offline Mode (`LOCAL_DEMO`)** | Running via `scripts/start_offline_demo.ps1` without internet | Preloaded Apollo 17 demo loads completely locally; external Cesium Ion / remote basemaps must degrade gracefully to local orthomosaic & DEM terrain mesh without crashing. |
