# LUNARIS V3.1 — Calibrated Stereo Reconstruction Capability Report (`STAGE 06F`)

**Module:** [`science/reconstruction/stereo/adapter.py`](../../science/reconstruction/stereo/adapter.py)  

---

## 1. Host Dependency Audit (`detect_stereo_stack`)

Inspected live Windows local runtime environment (`.venv-ml`):
- `asp_available`: **`false`** (`stereo` / `parallel_stereo` binaries not installed)
- `isis_available`: **`false`** (`ISISROOT` / `spiceinit` not present)
- `spice_available`: **`false`** (`spiceypy` not installed)
- `remote_linux_worker_configured`: **`false`** (`LUNARIS_STEREO_WORKER_URL` unset)
- **Reported Status:** **`UNSUPPORTED_PREREQUISITES`**

Per the Technical Lock and Priority Rule, stereo dependencies are NOT force-installed on Windows and no fake ASP worker outputs are fabricated.

---

## 2. Pair Eligibility & Output Validation Contracts

### `assess_stereo_pair_eligibility`
Enforces calibrated orbital stereo prerequisites prior to dispatching any isolated Linux stereo job:
1. Rejects **same-observation NAC Left/Right pairs** (`SAME_OBSERVATION_NAC_PAIR_NOT_ELIGIBLE`, matching Technical Lock Section 7: L/R images from a single NAC strip are NOT an automatic stereo pair).
2. Enforces convergence angle inside `[5.0°, 45.0°]`, illumination difference $\le 25^\circ$, overlap $\ge 0.15$, ISIS radiometric calibration, SPICE kernels, and live worker availability.

### `validate_stereo_dem_output` (`StereoDEMContract`)
Enforces source provenance, non-empty DEM hash, finite native GSD, completeness & coverage bounds, explicit vertical reference (`IAU_2015:30100`), **refuses reported RMSE unless `reference_comparison_performed = True`** (`RMSE_FABRICATION_BLOCKED`), and tags any synthetic geometry checks `SYNTHETIC_CONTRACT_VALIDATION_ONLY`.

### Apollo 17 DTM Distinction
The existing Apollo 17 `dem.tif` (`2.0 m/px`) is an upstream USGS/NASA LROC `NAC_DTM_APOLLO17_2M` product, not a LUNARIS ASP stereo reconstruction.
