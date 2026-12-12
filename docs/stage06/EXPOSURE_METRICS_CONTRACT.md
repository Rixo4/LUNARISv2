# LUNARIS V3.1 — Exposure Metrics, Identities & Event Definitions Contract

**Module:** [`science/mission/simulation/exposure.py`](../../science/mission/simulation/exposure.py) & [`science/mission/simulation/clearance.py`](../../science/mission/simulation/clearance.py)  

---

## 1. Mutually Exclusive Partition & Combinatorial Identities

For every realized touchdown pose $(x_i, y_i, \theta_i)$ across $N$ samples, `evaluate_touchdown_batch_exact` assigns two fundamental boolean indicators:
- `event_h[i]`: True iff the transformed spacecraft (`body`, `feet`, or `horizontal_clearance_margin_m` buffer) intersects any mapped obstacle polygon **or** exceeds `max_slope_deg` / `max_roughness_m`.
- `event_u[i]`: True iff the transformed envelope intersects any spatial `UNKNOWN` rectangle or exits valid observed raster coverage (`outside_observed`).

These induce a strict 4-cell partition of `[0, ..., N-1]`:
- `h_only_count`: $H \land \neg U$
- `u_only_count`: $\neg H \land U$
- `h_and_u_count`: $H \land U$
- `neither_count`: $\neg H \land \neg U$

`summarize_exposure_metrics` enforces hard runtime invariants before returning:
1. `h_only_count + u_only_count + h_and_u_count + neither_count == N`
2. `h_or_u_count == h_count + u_count - h_and_u_count`
3. Marginal probabilities obey $P(H \cup U) = P(H) + P(U) - P(H \cap U)$.

---

## 2. Explicit Language & Abstention Guardrails

1. **`complement_label`:**  
   The complement probability $1 - P(H \cup U)$ (`complement_neither_fraction`) is **never** labeled "Safe" or "Landing Success Probability". Its locked string field is:  
   `"Neither mapped event observed under the assumed scenario"`.
2. **Event Attribution (`cause_counts`):**  
   Independent root-cause tallies are reported per batch (`body_collision`, `foot_collision`, `clearance_violation`, `unknown_intersection`, `outside_observed`, `slope_exceeded`, `roughness_exceeded`).
3. **Horizontal Clearance Definition (`clearance_quantiles`):**  
   `min_m`, `p05_m`, `median_m`, `p95_m`, `max_m`, `collision_frequency`, with `definition = "unbuffered_nominal_footprint_to_mapped_obstacle_m"` and `zero_clearance_note = "0.0 m clearance indicates obstacle contact/intersection only, NOT penetration depth or vertical clearance."`.
4. **Abstention Non-Reward Rule:**  
   If a strict check or method produces zero feasible candidates (`candidates = []`), `p_h`, `p_u`, and `p_h_or_u` are strictly `null` (`None`) — never `0.0`.
