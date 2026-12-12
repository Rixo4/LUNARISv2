# LUNARIS V3.1 — Versioned Mission Scenario Architecture (`LUNARIS COMPARE`)

**Stage:** `06E — LUNARIS COMPARE`  
**Package:** `science/mission/comparison/` (`COMPARISON_ENGINE_VERSION = "06E-v1"`)  
**Engine & API Commit:** `24f67b8` (`feature/stage06-navigator`)  

---

## 1. Immutable Scenario Snapshots (`MissionScenarioRecord`)

Every saved scenario in [`science/mission/comparison/scenarios.py`](../../science/mission/comparison/scenarios.py) pins exact scientific provenance:
- `scenario_id` (`scen_<hex12>`), `parent_scenario_id` (supports non-destructive cloning/duplication via `duplicate_scenario_with_changes`), human-readable `label`, `notes`.
- **Evidence Pinning:** `dataset_id`, `analysis_id`, `revision_id`, `checkpoint_sha256`, `inference_profile`, `hazard_version`, `evidence_digest`.
- **Mission Snapshot:** Full canonicalized `profile`, `distribution`, `search_settings`, `screening_mode`, `stage_mode`.
- **Deterministic Digest:** `scenario_digest = sha256(...)[:24]` guaranteeing bit-exact configuration comparison.

---

## 2. Evidence Compatibility Guardrails (`check_scenario_compatibility`)

Before comparing scenarios in `MissionComparisonEngine.compare_scenarios_from_session`, `check_scenario_compatibility` verifies matching:
- `dataset_id`
- `revision_id`
- `checkpoint_sha256`
- `inference_profile`
- `hazard_version`

If any scenario originates from a different human verification revision, checkpoint SHA, or hazard version, `evidence_compatible = False` and explicit `compatibility_warnings` are emitted so configuration effects are never confounded with underlying map edits.

---

## 3. Shared Standard-Normal Pairing for Fair Cross-Scenario Deltas

Rather than comparing independent Monte Carlo seeds across spacecraft designs or dispersion assumptions, `compare_scenarios_from_session` draws **one shared `(z_xy, z_theta)` array** (`shared_standard_normal_digest`) transformed separately by each scenario's covariance matrix $L_s$ and mean offset:
- Different $\sigma_{x}, \sigma_y, \rho_{xy}, \sigma_\theta$ or lander footprints experience the exact same underlying normalized random draws (`common random numbers`).
- All differences in `P(H)`, `P(U)`, `P(H ∪ U)` report paired deltas + McNemar discordant counts (`a_only_discordant`, `b_only_discordant`) with `paired_independence_note`.
- Any abstaining scenario (e.g. `Micro 2m (<3px)` returning `UNSUPPORTED`) yields `abstained = True`, `p_* = null`, and `comparable = False` (`METHOD_ABSTAINED_NO_CANDIDATES`) — strictly forbidding silent `0.0` substitution.
