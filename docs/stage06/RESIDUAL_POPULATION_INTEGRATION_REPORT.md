# LUNARIS V3.1 — Residual Population Exposure Integration Report (`STAGE 06F`)

**Module:** [`science/mission/advanced/residual_exposure.py`](../../science/mission/advanced/residual_exposure.py)  
**Upstream Dependency:** [`science/population/pipeline.py`](../../science/population/pipeline.py) (`Stage 03F`)  

---

## 1. Strict Boundary Between Observed, Unknown & Extrapolated Exposure

`build_residual_population_exposure_summary` enforces every safeguard from Stage 03F & Technical Lock Section 6/9:
- **Official Unresolved Exposure Preserved Null (`None`):** Until `completeness_established == True` AND `validation_status == "INDEPENDENTLY_VALIDATED"` (co-located $< 0.3\text{ m/px}$ independent reference validation), `official_unresolved_exposure` and `official_unresolved_density_per_m2` strictly remain **`null`**.
- **Isolated Experimental Scenarios:** Any descriptive Poisson encounter probabilities from Stage 03F (`experimental_poisson_scenarios`) are surfaced strictly under `"HYPOTHETICAL_DESCRIPTIVE_POISSON_SCENARIO"` labels.
- **Locked Prohibitions Verified Programmatically:**
  - `modifies_authoritative_hazard_masks`: **`false`**
  - `generates_synthetic_boulder_coordinates`: **`false`**
  - `combined_with_monte_carlo_exposure`: **`false`** (never multiplies or combines unverified statistical encounters with Monte Carlo mapped hits assuming independence)

---

## 2. Apollo 17 Integration State

On Apollo 17 (`237` observed boulders), Stage 03F population modeling reports `EXPERIMENTAL_CONDITIONAL` with missing completeness validation (`external_validation_status = UNAVAILABLE`). Consequently, Stage 06F keeps `official_unresolved_exposure = null` while exposing descriptive Poisson reference numbers separately.
