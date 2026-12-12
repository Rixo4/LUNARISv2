# LUNARIS V3.1 — Stage 03D Threshold Uncertainty Propagation Report

**Modules:** [propagation.py](file:///C:/FILES/LUNARIS/science/uncertainty/propagation.py), [explanations.py](file:///C:/FILES/LUNARIS/science/uncertainty/explanations.py), [evidence.py](file:///C:/FILES/LUNARIS/science/uncertainty/evidence.py)  

---

## 1. Interval Propagation & Class Precedence

Preserves exact numeric codes (`0=LOW_MAPPED_HAZARD`, `1=CAUTION`, `2=HIGH_MAPPED_HAZARD`, `3=UNKNOWN`) without fabricating statistical failure probabilities (`landing_risk_probability = None`):
1. **Established Hard High Hazard Stays `HIGH_MAPPED_HAZARD (2)`:** Verified in `test_03` where a `5.0 m` boulder sitting inside a candidate dark crater shadow remains `HIGH_MAPPED_HAZARD (2)` while carrying `SHADOW_SUSPECTED` in `unknown_reason_flags.tif`.
2. **Uncertainty & Missingness Block False Green Terrain (`UNKNOWN = 3`):** Shadow-suspect (`SHADOW_SUSPECTED`), low-contrast (`LOW_LOCAL_CONTRAST`), missing observation (`OBSERVATION_MISSING`), missing terrain slope (`TERRAIN_EVIDENCE_MISSING`), missing required boulder height (`HEIGHT_ESTIMATE_UNAVAILABLE`), or unsupported detectability (`UNSUPPORTED_RESOLUTION`, `UNSUPPORTED_OBJECT_SIZE`, `MODEL_VALIDATION_PENDING`, `DETECTION_RECALL_INSUFFICIENT`, `INSUFFICIENT_EVALUATION_SAMPLES`) prevent `LOW_MAPPED_HAZARD` and map non-high terrain strictly to `UNKNOWN (3)`.
3. **Near-Threshold Interval Safety (`CAUTION = 1`):** Verified in `test_03` where `1.90 ± 0.20 m` vs `2.0 m` threshold upgrades an otherwise low cell conservatively to `CAUTION` with `MEASUREMENT_THRESHOLD_OVERLAP`.
