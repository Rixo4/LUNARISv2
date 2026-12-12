"""Coarse spatial heterogeneity, clustering diagnostics & terrain-stratum analysis (Task 10)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
from scipy import spatial, stats

from science.population.catalogue import DiameterDefinition, PopulationCatalogue


@dataclass(frozen=True)
class SpatialStratumRecord:
    """Population statistics for one coarse spatial block or terrain stratum."""

    stratum_id: str
    stratum_type: str  # "spatial_quadrant_block" | "terrain_slope_band"
    sample_count: int
    approx_area_m2: float | None
    density_per_m2: float | None
    density_per_100m2: float | None
    median_diameter_m: float | None
    p90_diameter_m: float | None
    mean_slope_deg: float | None
    sample_sufficient_for_independent_fit: bool


@dataclass(frozen=True)
class SpatialHeterogeneityResult:
    """Spatial dispersion, clustering tests & coarse-stratum heterogeneity assessment."""

    source_id: str
    diameter_definition: DiameterDefinition
    sample_count: int
    survey_area_m2: float
    grid_rows_x_cols: tuple[int, int]
    quadrat_counts: tuple[int, ...]
    dispersion_index_var_to_mean: float | None
    quadrat_csr_chi2: float | None
    quadrat_csr_pvalue: float | None
    clark_evans_nearest_neighbor_r: float | None
    mean_nearest_neighbor_m: float | None
    clustering_detected: bool
    clustering_status: str  # "CLUSTERED" | "CONSISTENT_WITH_CSR" | "OVERDISPERSED_OR_UNIFORM" | "INSUFFICIENT_SPATIAL_DATA"
    spatial_support_level: str  # "REGION_LEVEL_ONLY" | "COARSE_STRATIFIED_EXPLORATORY"
    strata: tuple[SpatialStratumRecord, ...]
    slope_strata: tuple[SpatialStratumRecord, ...]
    block_ids_per_record: tuple[int, ...]
    warnings: tuple[str, ...]

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "diameter_definition": self.diameter_definition,
            "sample_count": self.sample_count,
            "survey_area_m2": round(self.survey_area_m2, 3),
            "grid_rows_x_cols": list(self.grid_rows_x_cols),
            "quadrat_counts": list(self.quadrat_counts),
            "dispersion_index_var_to_mean": round(self.dispersion_index_var_to_mean, 4) if self.dispersion_index_var_to_mean is not None else None,
            "quadrat_csr_chi2": round(self.quadrat_csr_chi2, 4) if self.quadrat_csr_chi2 is not None else None,
            "quadrat_csr_pvalue": round(self.quadrat_csr_pvalue, 6) if self.quadrat_csr_pvalue is not None else None,
            "clark_evans_nearest_neighbor_r": round(self.clark_evans_nearest_neighbor_r, 4) if self.clark_evans_nearest_neighbor_r is not None else None,
            "mean_nearest_neighbor_m": round(self.mean_nearest_neighbor_m, 3) if self.mean_nearest_neighbor_m is not None else None,
            "clustering_detected": self.clustering_detected,
            "clustering_status": self.clustering_status,
            "spatial_support_level": self.spatial_support_level,
            "strata": [asdict(s) for s in self.strata],
            "slope_strata": [asdict(s) for s in self.slope_strata],
            "warnings": list(self.warnings),
        }


def analyze_spatial_heterogeneity(
    catalogue: PopulationCatalogue,
    *,
    diameter_definition: DiameterDefinition = "equivalent_diameter_m",
    n_rows: int = 3,
    n_cols: int = 3,
    min_stratum_fit_samples: int = 50,
    min_confidence: float | None = None,
) -> SpatialHeterogeneityResult:
    """Analyze coarse spatial heterogeneity & CSR clustering violations (never 1 m per-cell fits)."""
    if n_rows < 1 or n_cols < 1 or (n_rows * n_cols) < 2:
        raise ValueError("Spatial quadrat grid must contain at least 2 coarse blocks.")

    diams, accepted, _ = catalogue.extract_diameters(
        diameter_definition,
        min_confidence=min_confidence,
    )
    coords = [
        (idx, r.projected_x_m, r.projected_y_m, float(diams[idx]), r.dem_slope_deg)
        for idx, r in enumerate(accepted)
        if r.projected_x_m is not None and r.projected_y_m is not None
    ]

    n_spatial = len(coords)
    if n_spatial < 4:
        return SpatialHeterogeneityResult(
            source_id=catalogue.source_id,
            diameter_definition=diameter_definition,
            sample_count=n_spatial,
            survey_area_m2=catalogue.survey_area_m2,
            grid_rows_x_cols=(n_rows, n_cols),
            quadrat_counts=(),
            dispersion_index_var_to_mean=None,
            quadrat_csr_chi2=None,
            quadrat_csr_pvalue=None,
            clark_evans_nearest_neighbor_r=None,
            mean_nearest_neighbor_m=None,
            clustering_detected=False,
            clustering_status="INSUFFICIENT_SPATIAL_DATA",
            spatial_support_level="REGION_LEVEL_ONLY",
            strata=(),
            slope_strata=(),
            block_ids_per_record=tuple([0] * len(accepted)),
            warnings=("Fewer than 4 spatially georeferenced boulders; retaining strict region-level summary.",),
        )

    xs = np.array([c[1] for c in coords], dtype=np.float64)
    ys = np.array([c[2] for c in coords], dtype=np.float64)
    ds = np.array([c[3] for c in coords], dtype=np.float64)
    slopes = np.array([c[4] if c[4] is not None else np.nan for c in coords], dtype=np.float64)

    minx, maxx = float(np.min(xs)), float(np.max(xs))
    miny, maxy = float(np.min(ys)), float(np.max(ys))
    # Pad tiny epsilon so max boundary falls cleanly into last bin
    span_x = max(maxx - minx, 1.0)
    span_y = max(maxy - miny, 1.0)

    col_idx = np.clip(((xs - minx) / span_x * n_cols).astype(int), 0, n_cols - 1)
    row_idx = np.clip(((ys - miny) / span_y * n_rows).astype(int), 0, n_rows - 1)
    blk_ids_arr = row_idx * n_cols + col_idx

    # Map block ids back to full accepted list order
    block_ids_full = [0] * len(accepted)
    for k, c_item in enumerate(coords):
        block_ids_full[c_item[0]] = int(blk_ids_arr[k])

    n_blocks = n_rows * n_cols
    blk_area = catalogue.survey_area_m2 / n_blocks
    q_counts = np.bincount(blk_ids_arr, minlength=n_blocks)

    mean_q = float(np.mean(q_counts))
    var_q = float(np.var(q_counts, ddof=1)) if n_blocks > 1 else 0.0
    disp_idx = (var_q / mean_q) if mean_q > 0 else None
    chi2_val = float(np.sum(((q_counts - mean_q) ** 2) / max(mean_q, 1e-12))) if mean_q > 0 else None
    chi2_p = float(stats.chi2.sf(chi2_val, df=max(1, n_blocks - 1))) if chi2_val is not None else None

    # Clark-Evans nearest neighbor R = mean_r_obs / (0.5 / sqrt(lambda))
    pts = np.column_stack([xs, ys])
    tree = spatial.cKDTree(pts)
    dists, _ = tree.query(pts, k=2)
    nn_dists = dists[:, 1]
    mean_nn = float(np.mean(nn_dists))
    lam_pts = n_spatial / catalogue.survey_area_m2
    r_expected = 0.5 / math.sqrt(lam_pts) if lam_pts > 0 else None
    ce_r = (mean_nn / r_expected) if (r_expected and r_expected > 0) else None

    clustered = bool(
        (disp_idx is not None and disp_idx > 1.5 and chi2_p is not None and chi2_p < 0.05)
        or (ce_r is not None and ce_r < 0.90)
    )
    if clustered:
        c_status = "CLUSTERED"
    elif chi2_p is not None and chi2_p < 0.05 and (disp_idx is not None and disp_idx < 0.7):
        c_status = "OVERDISPERSED_OR_UNIFORM"
    else:
        c_status = "CONSISTENT_WITH_CSR"

    strata: list[SpatialStratumRecord] = []
    for b in range(n_blocks):
        m = blk_ids_arr == b
        cnt = int(np.count_nonzero(m))
        d_sub = ds[m]
        sl_sub = slopes[m & np.isfinite(slopes)]
        strata.append(
            SpatialStratumRecord(
                stratum_id=f"block_r{b // n_cols}_c{b % n_cols}",
                stratum_type="spatial_quadrant_block",
                sample_count=cnt,
                approx_area_m2=round(blk_area, 3),
                density_per_m2=round(cnt / blk_area, 6),
                density_per_100m2=round((cnt / blk_area) * 100.0, 4),
                median_diameter_m=round(float(np.median(d_sub)), 4) if d_sub.size > 0 else None,
                p90_diameter_m=round(float(np.quantile(d_sub, 0.90)), 4) if d_sub.size > 0 else None,
                mean_slope_deg=round(float(np.mean(sl_sub)), 3) if sl_sub.size > 0 else None,
                sample_sufficient_for_independent_fit=cnt >= min_stratum_fit_samples,
            )
        )

    # Descriptive terrain slope bands (note: stratum areas require DEM slope mask; left None unless provided)
    slope_bands = [
        ("slope_lt_5deg", slopes < 5.0),
        ("slope_5_to_15deg", (slopes >= 5.0) & (slopes < 15.0)),
        ("slope_ge_15deg", slopes >= 15.0),
    ]
    slope_records: list[SpatialStratumRecord] = []
    for name, smask in slope_bands:
        cnt = int(np.count_nonzero(smask))
        d_sub = ds[smask]
        sl_sub = slopes[smask & np.isfinite(slopes)]
        slope_records.append(
            SpatialStratumRecord(
                stratum_id=name,
                stratum_type="terrain_slope_band",
                sample_count=cnt,
                approx_area_m2=None,
                density_per_m2=None,
                density_per_100m2=None,
                median_diameter_m=round(float(np.median(d_sub)), 4) if d_sub.size > 0 else None,
                p90_diameter_m=round(float(np.quantile(d_sub, 0.90)), 4) if d_sub.size > 0 else None,
                mean_slope_deg=round(float(np.mean(sl_sub)), 3) if sl_sub.size > 0 else None,
                sample_sufficient_for_independent_fit=False,  # Without explicit stratum area + sufficient N
            )
        )

    enough_strata = sum(1 for s in strata if s.sample_sufficient_for_independent_fit) >= 2
    support_lvl = "COARSE_STRATIFIED_EXPLORATORY" if enough_strata else "REGION_LEVEL_ONLY"

    warnings: list[str] = [
        "Spatial statistical fitting is NEVER performed on individual 1 m hazard cells.",
        "Smooth extrapolated boulder-density rasters are NOT produced; sparse strata retain region-level support.",
    ]
    if support_lvl == "REGION_LEVEL_ONLY":
        warnings.append(
            f"Coarse spatial blocks average {n_spatial / n_blocks:.1f} mapped objects (< {min_stratum_fit_samples} threshold); "
            "retaining REGION_LEVEL_ONLY statistical support."
        )
    if clustered:
        warnings.append(
            f"Spatial clustering detected (dispersion I={disp_idx:.2f}, Clark-Evans R={ce_r:.2f}); "
            "homogeneous Poisson point-process assumptions are violated locally."
        )

    return SpatialHeterogeneityResult(
        source_id=catalogue.source_id,
        diameter_definition=diameter_definition,
        sample_count=n_spatial,
        survey_area_m2=catalogue.survey_area_m2,
        grid_rows_x_cols=(n_rows, n_cols),
        quadrat_counts=tuple(int(c) for c in q_counts),
        dispersion_index_var_to_mean=disp_idx,
        quadrat_csr_chi2=chi2_val,
        quadrat_csr_pvalue=chi2_p,
        clark_evans_nearest_neighbor_r=ce_r,
        mean_nearest_neighbor_m=mean_nn,
        clustering_detected=clustered,
        clustering_status=c_status,
        spatial_support_level=support_lvl,
        strata=tuple(strata),
        slope_strata=tuple(slope_records),
        block_ids_per_record=tuple(block_ids_full),
        warnings=tuple(warnings),
    )
