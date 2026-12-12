"""Touchdown covariance validation, Cholesky transform & dispersion contour ellipses (Task 02)."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from science.mission.evidence import MissionEvidenceBundle
from science.mission.simulation.contracts import TouchdownDistributionSpec


def validate_covariance_matrix(sigma_x_m: float, sigma_y_m: float, rho_xy: float) -> np.ndarray:
    """Validate 2x2 horizontal touchdown covariance matrix as symmetric positive semidefinite."""
    vals = (sigma_x_m, sigma_y_m, rho_xy)
    if not all(math.isfinite(float(v)) for v in vals):
        raise ValueError(f"Non-finite covariance values rejected: {vals}")
    if sigma_x_m < 0.0 or sigma_y_m < 0.0:
        raise ValueError(f"Negative standard deviations rejected: sigma_x={sigma_x_m}, sigma_y={sigma_y_m}")
    if rho_xy < -1.0 or rho_xy > 1.0:
        raise ValueError(f"Invalid correlation rho_xy={rho_xy}; must satisfy -1.0 <= rho_xy <= 1.0.")

    cov_xy = rho_xy * sigma_x_m * sigma_y_m
    cov = np.array([[sigma_x_m ** 2, cov_xy], [cov_xy, sigma_y_m ** 2]], dtype=np.float64)
    eigvals = np.linalg.eigvalsh(cov)
    if np.any(eigvals < -1e-10):
        raise ValueError(f"Invalid non-PSD covariance matrix; min eigenvalue={float(eigvals.min())}")
    return cov


def covariance_cholesky_factor(dist: TouchdownDistributionSpec) -> np.ndarray:
    """Return lower-triangular matrix `L` such that `L @ L.T == Sigma_xy` cleanly even when `sigma=0`."""
    cov = validate_covariance_matrix(dist.sigma_x_m, dist.sigma_y_m, dist.rho_xy)
    if dist.sigma_x_m == 0.0 and dist.sigma_y_m == 0.0:
        return np.zeros((2, 2), dtype=np.float64)
    if dist.sigma_x_m == 0.0:
        return np.array([[0.0, 0.0], [0.0, float(dist.sigma_y_m)]], dtype=np.float64)
    if dist.sigma_y_m == 0.0:
        return np.array([[float(dist.sigma_x_m), 0.0], [0.0, 0.0]], dtype=np.float64)
    # Handle exact |rho| == 1 boundary safely via eigendecomposition if Cholesky is singular
    if abs(abs(dist.rho_xy) - 1.0) <= 1e-12:
        sgn = 1.0 if dist.rho_xy >= 0 else -1.0
        return np.array([[float(dist.sigma_x_m), 0.0], [sgn * float(dist.sigma_y_m), 0.0]], dtype=np.float64)
    return np.linalg.cholesky(cov)


def transform_standard_normal_variates(
    z_xy: np.ndarray,
    z_theta: np.ndarray,
    dist: TouchdownDistributionSpec,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Map reusable `(N, 2)` and `(N,)` IID standard normal draws into physical `(dx_m, dy_m, dtheta_deg)`."""
    L = covariance_cholesky_factor(dist)
    disp = z_xy @ L.T
    dx_m = disp[:, 0] + float(dist.mean_x_m)
    dy_m = disp[:, 1] + float(dist.mean_y_m)
    dtheta_deg = z_theta * float(dist.orientation_sigma_deg)
    return dx_m, dy_m, dtheta_deg


_CONTOUR_SPECS: tuple[tuple[str, str, float], ...] = (
    ("1_sigma_39pct", "1-sigma (~39.3% bivariate)", 1.0),
    ("95_percent", "95% Probability Contour (chi2=5.9915)", math.sqrt(5.991464547107979)),
    ("3_sigma_98_9pct", "3-sigma (~98.9% bivariate)", 3.0),
)


def compute_dispersion_contours(
    center_x_m: float,
    center_y_m: float,
    dist: TouchdownDistributionSpec,
    evidence: MissionEvidenceBundle | None = None,
    *,
    num_vertices: int = 48,
) -> list[dict[str, Any]]:
    """Compute closed-form bivariate Gaussian covariance ellipses centered at candidate + mean bias."""
    cov = validate_covariance_matrix(dist.sigma_x_m, dist.sigma_y_m, dist.rho_xy)
    cx = float(center_x_m) + float(dist.mean_x_m)
    cy = float(center_y_m) + float(dist.mean_y_m)

    eigvals, eigvecs = np.linalg.eigh(cov)
    # Sort descending so semi_major >= semi_minor
    order = np.argsort(eigvals)[::-1]
    eigvals = np.maximum(eigvals[order], 0.0)
    eigvecs = eigvecs[:, order]
    angle_rad = math.atan2(float(eigvecs[1, 0]), float(eigvecs[0, 0]))
    angle_deg = math.degrees(angle_rad)

    thetas = np.linspace(0.0, 2.0 * math.pi, num_vertices + 1, dtype=np.float64)
    cos_t = np.cos(thetas)
    sin_t = np.sin(thetas)
    c_a = math.cos(angle_rad)
    s_a = math.sin(angle_rad)

    contours: list[dict[str, Any]] = []
    for contour_id, label, scale in _CONTOUR_SPECS:
        a_m = scale * math.sqrt(float(eigvals[0]))
        b_m = scale * math.sqrt(float(eigvals[1]))
        lx = a_m * cos_t
        ly = b_m * sin_t
        wx = cx + c_a * lx - s_a * ly
        wy = cy + s_a * lx + c_a * ly
        ring_m = [[round(float(x), 4), round(float(y), 4)] for x, y in zip(wx, wy)]
        ring_px = (
            [list(evidence.metric_to_pixel(float(x), float(y))) for x, y in zip(wx, wy)]
            if evidence is not None
            else []
        )
        contours.append(
            {
                "contour_id": contour_id,
                "label": label,
                "scale_factor": round(scale, 5),
                "semi_major_m": round(a_m, 4),
                "semi_minor_m": round(b_m, 4),
                "orientation_deg": round(angle_deg, 3),
                "center_projected_m": [round(cx, 4), round(cy, 4)],
                "ring_projected_m": ring_m,
                "ring_px": [[round(p[0], 2), round(p[1], 2)] for p in ring_px],
                "contour_disclaimer": "Assumed Gaussian probability contour ONLY; NOT a guaranteed touchdown boundary.",
            }
        )
    return contours
