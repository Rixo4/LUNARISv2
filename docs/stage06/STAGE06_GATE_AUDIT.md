# Stage 06 — Authoritative Engineering vs Scientific Gate Audit (`G0–G7`)

**Audit Helper:** `science/mission/advanced/evidence_gates.py::audit_g3_to_g6_gates`  
**Mandatory Policy:** Engineering completion never substitutes for scientific gate passage (`G1–G7`). LUNARIS V3.1 preserves strict honesty across API responses, reports, and UI indicators.

---

## Gate Matrix

| Gate | Scope | Engineering / Software Verification | Formal Scientific Gate Status | Blocking Requirements for Passage |
| --- | --- | --- | --- | --- |
| **G0** | Data Integrity & Leakage-Free Splits | `COMPLETE_AND_VERIFIED` (hash-verified splits, `0` tile leakage) | **`PASSED`** *(Data Only)* | — |
| **G1** | Perception Detector Validation | `FUNCTIONALLY_COMPLETE` (`EXP-C` fallback active) | **`NOT_PASSED`** | Complete RTX 5070 experiments (`E01`, `E05`, `E02`/`E04`/`E08`), adjudicate `25` disputed eval tiles, pass independent geographic validation |
| **G2** | Geospatial, Hazard & Photometry/Pop Science | `IMPLEMENTED_STAGE03A_TO_03G` (`LunarisScienceEngine`) | **`NOT_PASSED`** | Blocked by **G1**, single-acquisition solar geometry (`SOLAR_GEOMETRY_UNAVAILABLE` on Apollo 17), and unvalidated unresolved rock population completeness |
| **G3** | Backend, APIs & Full-Stack Offline App | `VERIFIED_OFFLINE` (FastAPI `68` paths / `47` schemas, BOLA/RBAC, worker isolation, Next.js `15`, Chrome `158` E2E) | **`NOT_PASSED`** | Blocked by **G1**, **G2**, and Stage 07 live cloud (Supabase/R2/PostGIS/Docker) verification |
| **G4** | Touchdown Simulation & Height-Aware Landing | `VERIFIED_OFFLINE` (`PCG64` MC, scrambled `Sobol`, `Phi(-1.0)` & zero-error parity, exact SE(2), `HEIGHT_EVIDENCE_UNAVAILABLE` strict abstention) | **`NOT_PASSED`** | Blocked by **G1**; Apollo 17 `height_m = null` keeps strict 3D height abstention active as designed |
| **G5** | Comparative Mission Science | `VERIFIED_ON_APOLLO17_DEMO` (shared-domain & shared-draw `LUNARIS Exact` vs `Baseline A/B`; `Baseline B` `5,091`/`2,756` false acceptances vs `LUNARIS Exact` `0`) | **`NOT_PASSED`** | Cannot pass **G5** on Apollo 17 demo terrain alone; requires independent held-out reviewed terrain evaluation |
| **G6** | Advanced Reconstruction, Stereo & Rover | `PARTIAL_VERIFIED_OFFLINE` (`06C` circumscribed A* & blocked unknown, `7` synthetic height fixtures, synthetic multi-illum fusion, ASP/ISIS dependency probe) | **`NOT_PASSED`** | Real multi-illumination LROC single-orbit strips + calibrated stereo pair + remote Linux ASP/ISIS/SPICE worker |
| **G7** | Independent Acceptance & Deployment | `HANDOVER_READY` (Stage 07 checklists & scripts documented in `docs/stage07/`) | **`NOT_PASSED`** | Blocked by **G1–G6** + end-to-end cloud staging & finals acceptance execution |

---

## Explicit Release Guardrails

- `is_flight_certified` is hardcoded **`false`** across `mission_provenance`, `build_unified_mission_explanation`, `LandingOptimizationResult`, `RoverRouteResult`, `TouchdownSimulationResult`, and `MissionReport`.
- No Apollo 17 site or candidate landing pose is labeled "safe" or "flight-ready"; strict mode abstains whenever evidence gaps apply, and exploratory candidates are visibly marked exploratory only.
