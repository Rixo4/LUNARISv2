# LUNARIS V3.1 — Multi-Illumination Registration & Fusion Validation Report (`STAGE 06F`)

**Modules:** [`science/reconstruction/illumination/registration.py`](../../science/reconstruction/illumination/registration.py) & [`science/reconstruction/illumination/fusion.py`](../../science/reconstruction/illumination/fusion.py)  

---

## 1. Scientific Registration & Scale Discipline (`validate_observation_pair_registration`)

Repeated-observation alignment strictly enforces:
- **CRS Equivalence:** Rejects mixed lunar/local frames (`CRS_MISMATCH`).
- **Overlap & Coverage:** Requires ground overlap $\ge 15\%$ (`INSUFFICIENT_OVERLAP`).
- **No Silent Resolution Inflation:** Rejects pairs with `gsd_ratio > 2.0` (`INCOMPATIBLE_RESOLUTION: refuses silent upsampling`).
- **Independent Tie-Point Residuals:** Computes `rmse_m` and `max_residual_m`, failing pairs above `max_rmse_m = 1.5 m` (`REGISTRATION_RESIDUAL_TOO_HIGH`).
- **Visual Mosaic Separation:** Any visual display composite remains isolated (`visual_mosaic_separate_from_science = True`) from per-strip scientific detection inputs.

---

## 2. Visibility-Aware Association States (`fuse_repeated_observations`)

Native per-observation detections are transformed into a shared lunar metric frame without combining raw detector confidences or suppressing conflicts:

| Association State | Meaning & Scientific Handling | Verified in Stage 06F Test |
| --- | --- | --- |
| `matched` | Detection corroborated within tolerance (`<= 1.5 m`); raw per-strip confidences preserved in `raw_confidence_preserved`. | **PASS** |
| `unique_supported_observation` | Detection lies outside other strip coverage; retained honestly with single-strip provenance. | **PASS** |
| `ambiguous_correspondence` | Multiple detections within matching radius; flagged for human review. | **PASS** |
| `registration_insufficient` | Strip failed RMSE/CRS/resolution/mosaic validation; detections excluded from merging & flagged. | **PASS** |
| `visibility_insufficient` | Strip covers coordinate, but local visibility/shadow mask obscures target -> **non-detection is NOT boulder disappearance**. | **PASS** |
| `conflicting_observations` | Visible unobstructed disagreement or large diameter discrepancy; retained & flagged (`review_required = True`) rather than silently discarded. | **PASS** |

---

## 3. Current Validation Status

- **Synthetic Validation:** All registration, offset recovery, obscured-region preservation, conflict flagging, mosaic rejection, and resolution-ratio rejection behaviors **PASSED** in [`tests/test_stage06fg_reconstruct_mission.py`](../../tests/test_stage06fg_reconstruct_mission.py).
- **Real Apollo 17 Status:** Pending external multi-orbit LROC NAC CDR strip acquisition; not fabricated locally (`repeated_observation_registration` and `multi_illumination_fusion` report `MISSING_REQUIRED_DATA`).
