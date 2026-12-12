# LUNARIS V3.1 — Stage 03E Height Uncertainty Propagation Report

**Module:** [uncertainty.py](file:///C:/FILES/LUNARIS/science/photometry/uncertainty.py)  

---

## 1. Error Sources & Strict Non-Fabrication Policy

- **Deterministic Sensitivity Mode (`deterministic_sensitivity_NOT_statistical_ci`):**
  - Shadow-length boundary quantization (`±0.5 px` along anti-solar vector + optional `casting_ambiguity_px`) -> `shadow_boundary_sensitivity_m`.
  - Solar angle sensitivity (`±solar_incidence_uncertainty_deg`) evaluated ONLY when explicitly documented (`solar_angle_sensitivity_m = None` when undocumented).
  - Terrain elevation delta uncertainty (`±terrain_elevation_diff_uncertainty_m`) evaluated ONLY when explicitly supplied (`unavailable_components` lists missing sources honestly).
- **Seeded Monte Carlo Mode (`seeded_monte_carlo`):** Raises `ValueError` unless explicit `sigma_shadow_m`, `sigma_solar_elev_deg`, and `sigma_terrain_dz_m` are supplied; never invents arbitrary Gaussian distributions.
- **Apollo 17 Behavior:** Because `solar_geometry` is `SOLAR_GEOMETRY_UNAVAILABLE`, all `237` boulders retain `height_m = null`, `height_lower_m = null`, `height_upper_m = null`, `height_uncertainty_type = null`.
