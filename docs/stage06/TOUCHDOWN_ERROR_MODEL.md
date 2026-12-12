# LUNARIS V3.1 — Touchdown Error Model & Dispersion Contours Contract

**Module:** [`science/mission/simulation/distributions.py`](../../science/mission/simulation/distributions.py) & [`science/mission/simulation/contracts.py`](../../science/mission/simulation/contracts.py)  

---

## 1. Error Model Specification (`TouchdownDistributionSpec`)

Each conditional simulation explicitly records an assumed 3-DOF horizontal + azimuth dispersion specification relative to a candidate nominal landing pose `(x_m, y_m, theta_deg)`:

- **Mean Systematic Bias:** `(mean_x_m, mean_y_m)` in projected lunar metric coordinates (metres), allowing off-nominal guidance bias sweeps.
- **2D Horizontal Dispersion Covariance Matrix** ($\Sigma_{xy}$ in $\mathrm{m}^2$):

$$\Sigma_{xy} = \begin{bmatrix} \sigma_x^2 & \rho_{xy}\sigma_x\sigma_y \\ \rho_{xy}\sigma_x\sigma_y & \sigma_y^2 \end{bmatrix}$$

- **Independent Touchdown Azimuth Dispersion:** $\Delta\theta \sim \mathcal{N}(0, \sigma_\theta^2)$ in degrees (`orientation_sigma_deg`, bounded in `[0, 180]`), wrapped into `[0, 360)` when transforming spacecraft geometry.
- **Assumption Disclaimer:** Stored verbatim on every spec (`"Assumed scenario dispersion model for conditional evaluation ONLY; NOT empirically measured spacecraft dispersion."`).

---

## 2. Positive Semidefinite (PSD) & Degenerate Boundary Validation

`validate_covariance_matrix(sigma_x_m, sigma_y_m, rho_xy)` strictly enforces:
1. All parameters are finite (`math.isfinite`).
2. $\sigma_x \ge 0$ and $\sigma_y \ge 0$.
3. Correlation strictly inside $[-1.0, 1.0]$; values outside `[-1, 1]` or `NaN`/`Inf` raise `ValueError` synchronously.
4. Minimum eigenvalue from `numpy.linalg.eigvalsh` satisfies $\lambda_{\min} \ge -10^{-10}$.

**Degenerate Boundaries Handled Cleanly by `covariance_cholesky_factor`:**
- Zero-error deterministic case ($\sigma_x = \sigma_y = 0$): returns $\mathbf{0}_{2\times 2}$ without `LinAlgError`.
- Single-axis line dispersion ($\sigma_x = 0$ or $\sigma_y = 0$): returns exact diagonal factor.
- Rank-1 collinear correlation ($|\rho_{xy}| = 1$): constructs exact rank-1 lower-triangular factor without singular Cholesky crash.

Standard normal variates $(Z_{xy}, Z_\theta)$ are mapped via:
```python
dx_m, dy_m, dtheta_deg = transform_standard_normal_variates(z_xy, z_theta, dist)
```
where $\mathbf{d}_{xy} = Z_{xy} L^\top + [\mu_x, \mu_y]$.

---

## 3. Exact Analytical Dispersion Contours

`compute_dispersion_contours` diagonalizes $\Sigma_{xy}$ via `np.linalg.eigh` and emits 48-vertex closed polygon ellipses (both metric `m` and image pixel `px` coordinates) at:

| Contour ID | Scale Factor $s$ | Interpretation (2D Gaussian) |
| --- | --- | --- |
| `1_sigma_39pct` | $s = 1.0$ | $1\sigma$ ellipse ($\approx 39.3\%$ bivariate probability mass) |
| `95_percent` | $s = \sqrt{\chi^2_{2, 0.95}} = \sqrt{5.991464547107979}$ | $95\%$ bivariate Gaussian probability contour |
| `3_sigma_98_9pct` | $s = 3.0$ | $3\sigma$ ellipse ($\approx 98.9\%$ bivariate probability mass) |

Every contour is strictly anchored to `(center_x_m + mean_x_m, center_y_m + mean_y_m)` and rendered in both **2D Regional Canvas** (`Regional2DCanvas.tsx`) and **3D DEM Terrain Viewer** (`LunarTerrain3DViewer.tsx` projecting the 95% contour onto the terrain mesh).
