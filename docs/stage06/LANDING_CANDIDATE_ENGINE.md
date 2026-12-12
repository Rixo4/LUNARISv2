# LUNARIS V3.1 — Stage 06A Landing Candidate Generation & Compatibility Engine

**Modules:** [`evidence.py`](../../science/mission/evidence.py), [`compatibility.py`](../../science/mission/compatibility.py), [`candidate_generation.py`](../../science/mission/candidate_generation.py), [`explanations.py`](../../science/mission/explanations.py)

---

## 1. Mission Evidence Bundle & Pairwise-Disjoint `UNKNOWN` Indexing

`assemble_mission_evidence_from_session` transforms Stage 03 session outputs into an immutable `MissionEvidenceBundle`:
- **Obstacle Filtering & Indexing:** Keeps accepted/active boulder polygons whose physical diameter satisfies `diameter_m >= min_hazardous_obstacle_m`, builds a metric `STRtree` (`obstacle_tree`), rasterizes `mapped_obstacle_mask`, and computes exact Euclidean distance transform `distance_to_obstacle_m` across `(H, W)` metric cells.
- **Disjoint Row-Run `UNKNOWN` Compression:** Masks `UNKNOWN` hazard cells, Stage 03D `SHADOW_SUSPECTED | LOW_LOCAL_CONTRAST | OBSERVATION_MISSING | TERRAIN_EVIDENCE_MISSING` uncertainty bitflags, and unobserved edge pixels into `unknown_evidence_mask`, then run-length encodes contiguous `True` spans along each raster row into **pairwise-disjoint axis-aligned boxes** indexed by `unknown_tree` (`STRtree`).
  - *Performance impact:* On Apollo 17, `14,648` individual `UNKNOWN` pixels compress cleanly into **`2,045`** disjoint rectangles with zero overlapping double-counts during exact `intersection().area` accumulation.
- **Session Evidence Caching:** `_SESSION_EVIDENCE_CACHE` (capacity `8` LRU) caches `MissionEvidenceBundle` by `(analysis_id, revision_id, hazard_version, min_hazardous_obstacle_m)`. Cold assembly takes `10,231.065 ms`; warm cache hits take **`0.101 ms`** (`101,297.7x` speedup).

---

## 2. Scientific Gate & Abstention Policy (`assess_landing_mission_gate`)

Before generating or optimizing any pose, `assess_landing_mission_gate` enforces four hierarchical gates:

1. **Physical Resolution Floor (`< 3.0 px`):** If `min_hazardous_obstacle_m / native_imagery_gsd_m < 3.0` (e.g., `1.2 m` obstacle at `0.6 m/px` = `2.00 px`), returns **`UNSUPPORTED`** immediately (`exploratory_permitted = False` if `< 2.0 px` or vertical height strictly required).
2. **Stage 02 Detector Gate (`G1`):** When `evidence.g1_validated == False` (`lunaris-v3-exp-c-yolo26s-seg`), strict mode blocks with `DETECTABILITY_INSUFFICIENT` and returns `INSUFFICIENT_EVIDENCE` with zero official recommendations (`candidates: []`).
3. **Vertical Clearance & Terrain Gates:** Individual boulder `height_m` remains `null` until calibrated solar acquisition geometry is available; V1 restricts checks to 2D horizontal geometry unless `require_vertical_clearance_evidence=True` (which triggers strict abstention). Missing DEMs (`require_terrain_evidence=True`) trigger `REQUIRED_TERRAIN_UNAVAILABLE`.
4. **Exploratory Mapped-Only Screening:** When explicitly requested (`exploratory_mapped_only`) and physically permitted (`>= 2.0 px`), candidates evaluated against mapped boulders + `UNKNOWN` exclusion + DEM slope are clearly labeled **`LIMITED_SCREENING_ONLY` / `LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY`** with full scientific disclaimers.

---

## 3. Admissible Coarse Screening (`generate_coarse_candidates`)

Coarse screening accelerates search without false negatives via conservative inscribed-radius checks at `(position_step_m, orientation_step_deg)`:
- A center `(x_m, y_m)` is rejected early ONLY if it fails a **necessary** condition guaranteed across any rotation:
  1. **Observed Domain:** Cell must lie inside valid `observed_mask`.
  2. **Inscribed Footprint Bound:** Inscribed radius $r_{\text{in}} = \frac{1}{2}\min(\text{width}, \text{length}) + \text{margin} - \frac{1}{\sqrt{2}}\max(\Delta x, \Delta y)$; if `distance_to_obstacle_m[r, c] < r_in`, every pose at that center intersects an obstacle.
  3. **Zero-Unknown Guard:** When `max_allowed_unknown_fraction == 0.0`, cells inside `unknown_evidence_mask` fail unconditionally.
  4. **Coarse Center Slope Margin:** Rejects center slope only if $\text{slope\_deg}[r, c] > \text{max\_slope\_deg} + 10^\circ$ tolerance (leaving subtle local variation to exact multi-cell sampling in Stage 06B).

On Apollo 17 (`2.0 m` step, `standard_lander_4m`): `63,504` coarse centers generated in **`312.907 ms`**, pruning `9,169` invalid centers (`2,513` inscribed clearance, `3,651` unknown center, `3,005` steep slope) and leaving **`54,335`** valid centers for bounded exact evaluation.
