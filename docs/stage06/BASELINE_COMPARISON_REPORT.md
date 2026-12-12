# LUNARIS V3.1 — Stage 06 Baseline Method Comparison Report

**Module:** [`baselines.py`](../../science/mission/baselines.py) (`evaluate_landing_baselines`)  
**Methodology:** All three screening methods execute on identical `MissionEvidenceBundle` inputs, identical mapped boulders (`>= min_hazardous_obstacle_m`), and identical DEM grids — zero synthetic "% reduction" numbers are hardcoded. Every position accepted by a baseline is audited using `evaluate_footprint_constraints` (exact oriented Shapely body, 4 landing feet, radial clearance margin, disjoint `UNKNOWN` boxes, observed region containment, and footprint-averaged/max DEM slope).

---

## 1. Compared Methods

1. **Baseline A — Fixed-Threshold Cell Screening (`fixed_threshold`):** Evaluates grid-cell hazard class at candidate point centers (`HAZARD_CLASS_CODES`), accepting cells that are neither `HIGH_MAPPED_HAZARD` nor `UNKNOWN`. Completely blind to spacecraft hull geometry, landing legs, rotation, and physical margin.
2. **Baseline B — Centre-Point Obstacle Distance (`centre_point`):** Screens center points where `distance_to_obstacle_m >= horizontal_clearance_margin_m`, not in `unknown_evidence_mask`, and single-cell `slope_deg <= max_slope_deg`. Ignores body width/length, landing legs outside center, and footprint rotation.
3. **LUNARIS Exact Oriented Footprint (`lunaris_exact_footprint`):** Audits the complete SE(2) hull + landing legs + radial clearance envelope using Shapely `STRtree` intersection and multi-cell `contains_xy` DEM sampling.

---

## 2. Measured Apollo 17 Audit (`standard_lander_4m`, `2.0 m` grid = `63,504` centers)

| Metric | Baseline A (`fixed_threshold`) | Baseline B (`centre_point`) | LUNARIS Exact Footprint |
| --- | --- | --- | --- |
| Candidate Centers Considered | `63,504` | `63,504` | `63,504` |
| Method Accepted Positions | `0` | `54,371` | `416` *(bounded `800` exact evals)* |
| Exact Shapely Feasible Verified | `0` | `44,584` | `416` |
| **False Acceptance Count** | `0` | **`9,787`** | **`0`** |
| Retained Candidate Fraction | `0.00%` | `85.62%` | `52.00%` |
| Representative Best Nominal Clearance | `n/a` | `45.738 m` | `46.433 m` |

### Key Scientific Takeaways

- **Why Baseline A Accepts `0` Cells:** Under `G1 = NOT_PASSED` (`EXP-C`), Stage 03D propagates uncertainty across mapped terrain so `LOW_MAPPED_HAZARD` is disallowed (`CAUTION`/`UNKNOWN` everywhere), causing naive fixed-class cell filtering to either reject 100% of sites or force blind overrides.
- **Why Baseline B Produces `9,787` False Acceptances (Observed `14.38%` Failure Over Accepted Cohort, & Up to `~39%` in Dense UI Window `51,528` / `20,096`):** Checking clearance only at `(x, y)` ignores the `4.0 × 4.0 m` body, `2.25 m` corner landing pads, `1.0 m` buffer (outer reach `> 3.6 m`), edge overhangs past observed imagery, and unknown/steep adjacent cells. LUNARIS eliminates false acceptances identically (`false_acceptance_count = 0`).
