# LUNARIS V3.1 — Height-Aware Spacecraft Clearance Report (`STAGE 06F`)

**Module:** [`science/mission/advanced/height_clearance.py`](../../science/mission/advanced/height_clearance.py)  
**API Route:** `POST /v1/analyses/{analysis_id}/mission-height-check`  

---

## 1. Authoritative Architecture & Non-Relaxation Rule

Stage 06F provides an **optional** vertical underbody-clearance assessment layered strictly *above* the conservative 2D horizontal exclusion baseline (`Stage 06A/06B`):
1. Hard landing-foot collision and mandatory horizontal clearance envelope violations **always** take precedence (`FOOT_HORIZONTAL_EXCLUSION`) regardless of boulder height.
2. Underbody vertical clearance (`HeightClearanceAssessment`) can evaluate candidate obstacles **only** when:
   - Validated individual obstacle height (`height_m != null`) and uncertainty bounds (`height_lower_m`, `height_upper_m`) exist.
   - Solar photometric or calibrated stereo geometry is verified (`geometry_verified = True`).
   - DEM terrain and vertical reference compatibility are established (`terrain_available = True`, `vertical_reference_compatible = True`).
3. Whenever any prerequisite is missing, the engine strictly returns **`HEIGHT_EVIDENCE_UNAVAILABLE`** (`vertical_clearance_verified = False`).
4. Whenever `[height_lower_m, height_upper_m]` overlaps `underbody_clearance_m`, it returns **`HEIGHT_UNCERTAINTY_OVERLAP`** rather than clearing the obstacle.

---

## 2. Actual Apollo 17 Height Availability & Synthetic Validation Matrix

- **Apollo 17 Real Catalogue (`237` boulders):** Because constituent LROC NAC mosaic acquisitions lack verifiable single-acquisition solar backplanes (`SOLAR_GEOMETRY_UNAVAILABLE`) and NASA ASP/ISIS stereo reconstruction is unavailable locally, **all `237` real boulder heights remain `null`**. Calling `/mission-height-check` with `use_synthetic_fixture = false` returns **`HEIGHT_EVIDENCE_UNAVAILABLE`**.
- **Seven Controlled Synthetic Validation Fixtures (`test_stage06f_height_aware_clearance_all_seven_cases_and_null_abstention` — PASSED):**

| Synthetic Case (Non-Lunar Fixture) | Expected Status | Observed Status | `vertical_clearance_verified` | `conservative_2d_preserved` |
| --- | --- | --- | --- | --- |
| 1. Height `<` Clearance (`[0.3, 0.5] m < 1.2 m`) | `COMPATIBLE_UNDERBODY` | `COMPATIBLE_UNDERBODY` | `true` | `true` |
| 2. Height `>` Clearance (`[1.4, 1.8] m > 1.2 m`) | `HEIGHT_EXCEEDS_UNDERBODY` | `HEIGHT_EXCEEDS_UNDERBODY` | `false` | `true` |
| 3. Uncertainty Overlaps Limit (`[0.8, 1.35] m vs 1.2 m`) | `HEIGHT_UNCERTAINTY_OVERLAP` | `HEIGHT_UNCERTAINTY_OVERLAP` | `false` | `true` |
| 4. Unknown Obstacle Height (`height_m = null`) | `HEIGHT_EVIDENCE_UNAVAILABLE` | `HEIGHT_EVIDENCE_UNAVAILABLE` | `false` | `true` |
| 5. Landing-Foot Intersection (`height 0.1 m` ignored) | `FOOT_HORIZONTAL_EXCLUSION` | `FOOT_HORIZONTAL_EXCLUSION` | `false` | `true` |
| 6. Missing Terrain Evidence (`terrain_available = false`) | `MISSING_TERRAIN_OR_VERTICAL_REF` | `MISSING_TERRAIN_OR_VERTICAL_REF` | `false` | `true` |
| 7. Incompatible Vertical Reference (`false`) | `MISSING_TERRAIN_OR_VERTICAL_REF` | `MISSING_TERRAIN_OR_VERTICAL_REF` | `false` | `true` |

Every synthetic response strictly carries `is_synthetic = true` and `SYNTHETIC_NON_LUNAR_VALIDATION_DATA`.
