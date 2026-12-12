# LUNARIS V3.1 — Stage 05 API & TypeScript Integration Guide

## 1. Frozen Artifacts
- **OpenAPI Specification:** [`docs/stage04/openapi.json`](file:///C:/FILES/LUNARIS/docs/stage04/openapi.json) (`52` paths, `33` schemas)
- **Generated TypeScript DTOs:** [`docs/stage04/types.ts`](file:///C:/FILES/LUNARIS/docs/stage04/types.ts)

## 2. Core Endpoint Wiring Map
| UI Feature | Backend Endpoint | Method | Caching / Streaming |
|---|---|---|---|
| System Status Banner | `/health`, `/ready` | `GET` | Poll `/ready` every 15–30 s (`readiness_cache.stale` shown honestly) |
| Model & Dataset Picker | `/v1/models`, `/v1/datasets`, `/v1/datasets/upload` | `GET`/`POST` | Untrained models (`checkpoint_available=false`) disabled cleanly |
| Create Analysis & Live Job Feed | `/v1/analyses`, `/v1/jobs/{job_id}/events?stream=true` | `POST`/`GET` | Native `EventSource` SSE (fallback polling `/v1/jobs/{job_id}`) |
| Map Layer Registry | `/v1/analyses/{id}/layers` | `GET` | Render exact `19` registered layers, badges for `availability_status` |
| Raster Tile & COG Streaming | `/v1/analyses/{id}/layers/{layer_id}/tiles/{z}/{x}/{y}` | `GET` | Cache keyed by `artifact_version` + query params; honor `ETag` |
| Interactive Point Inspector | `/v1/analyses/{id}/layers/{layer_id}/inspect` | `GET` | Pass `row,col` or `lon_deg,lat_deg` or `px_x,px_y` |
| Boulder Catalogue & Spatial Vector | `/v1/analyses/{id}/boulders`, `/v1/analyses/{id}/boulders/spatial` | `GET` | Use `geometry_mode=simplified` zoomed out, `full` zoomed in |
| Dynamic Hazard Sliders | `/v1/analyses/{id}/hazards/recalculate` | `POST` | Synchronous threshold tweak (`~77 ms`); async `202` if grid/window changes |
| Mission Compatibility Studio | `/v1/analyses/{id}/missions/assess` | `POST` | Renders `SUPPORTED` / `LIMITED` / `UNSUPPORTED` / `INSUFFICIENT_EVIDENCE` |
| Human Verification Workbench | `/v1/analyses/{id}/reviews`, `/revisions/{rev}/restore` | `POST` | Include `expected_parent_revision_id` (handle `409 Conflict` refresh) |
| Export Bundle Download | `/v1/analyses/{id}/exports`, `/exports?download_zip=true` | `POST`/`GET` | Verify `X-Lunaris-Sha256` & present `LUNARIS_ANALYSIS.zip` |

## 3. Authentication Headers
- In `LOCAL_DEMO` (`127.0.0.1`), loopback requests work seamlessly with `local_demo` identity.
- In `token` / `supabase` mode, attach `Authorization: Bearer <token>` on every API and tile fetch request (never put JWTs in URL query strings).

