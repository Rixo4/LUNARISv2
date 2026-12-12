"""Unified Stage 06 mission evidence assembly & spatial indexing (Tasks 03 & 06)."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any, Sequence

import numpy as np
from scipy.ndimage import distance_transform_edt, generic_filter
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

from science.geospatial.coordinates import AffineTransform2D
from science.geospatial.crs import LunarCRSDefinition, build_projection
from science.geospatial.raster import RasterProduct
from science.hazards.abundance import boulder_metric_polygon
from science.hazards.clearance import _rasterize_polygons_to_grid
from science.hazards.explanations import HAZARD_CLASS_CODES
from science.hazards.grid import MetricAnalysisGrid
from science.schemas.contracts import BoulderCatalogueRecord


@dataclass(frozen=True)
class MissionEvidenceBundle:
    """Immutable mission evidence snapshot combining obstacles, unknown masks, and terrain."""

    analysis_id: str | None
    revision_id: str
    hazard_version: int
    evidence_digest: str
    grid: MetricAnalysisGrid
    source_raster: RasterProduct | None
    min_hazardous_obstacle_m: float

    mapped_obstacle_ids: tuple[str, ...]
    mapped_obstacle_polys_m: tuple[Polygon, ...]
    obstacle_tree: STRtree | None
    mapped_obstacle_mask: np.ndarray  # bool (H, W)
    distance_to_obstacle_m: np.ndarray  # float32 (H, W)

    observed_mask: np.ndarray  # bool (H, W)
    observed_region_poly_m: Any  # Shapely Polygon / MultiPolygon of observed cells
    outside_observed_polys_m: tuple[Polygon, ...]

    unknown_evidence_mask: np.ndarray  # bool (H, W) (includes low visibility / unresolved uncertainty)
    unknown_union_m: Any  # Shapely geometry of unknown cells within or bordering region
    unknown_polys_m: tuple[Polygon, ...]
    unknown_tree: STRtree | None
    distance_to_unknown_m: np.ndarray  # float32 (H, W)

    other_hazard_mask: np.ndarray  # bool (H, W) HIGH_MAPPED_HAZARD cells
    elevation_m: np.ndarray  # float32 (H, W) strict NaN on unavailable
    slope_deg: np.ndarray  # float32 (H, W) strict NaN on unavailable
    roughness_m: np.ndarray  # float32 (H, W) 3x3 local DEM relief stddev, strict NaN on unavailable
    terrain_valid_mask: np.ndarray  # bool (H, W)
    terrain_available: bool
    roughness_baseline_m: float | None

    g1_validated: bool
    height_available: bool
    visibility_clear_fraction: float
    observed_coverage_fraction: float
    empirical_detectability_supported: bool
    applicable_empirical_recall: float | None
    model_id: str
    checkpoint_sha256: str
    inference_profile: str
    evidence_notes: tuple[str, ...] = field(default_factory=tuple)
    distance_to_observed_edge_m: np.ndarray | None = None

    def metric_to_pixel(self, x_m: float, y_m: float) -> tuple[float, float]:
        """Convert projected/local `(x_m, y_m)` into source imagery pixel coordinates `[px, py]`."""
        if self.source_raster is not None and self.source_raster.transform is not None:
            c, r = self.source_raster.transform.inverse(x_m, y_m, offset="corner")
            return float(c), float(r)
        gsd = self.grid.native_imagery_gsd_m or self.grid.cell_size_x_m
        if self.grid.coordinate_system_mode == "image_local":
            return float(x_m / gsd), float(-y_m / gsd)
        c, r = self.grid.transform.inverse(x_m, y_m, offset="corner")
        return float(c * (self.grid.cell_size_x_m / gsd)), float(r * (self.grid.cell_size_y_m / gsd))

    def metric_to_lonlat(self, x_m: float, y_m: float) -> tuple[float, float] | None:
        if self.grid.coordinate_system_mode != "lunar_georeferenced" or self.grid.crs is None:
            return None
        proj = build_projection(self.grid.crs)
        lon, lat = proj.xy_to_lonlat(x_m, y_m)
        return float(round(lon, 7)), float(round(lat, 7))


def _compute_observed_edge_distance_m(observed: np.ndarray, grid: MetricAnalysisGrid) -> np.ndarray:
    """Euclidean distance (m) from each observed cell center to the nearest unobserved cell or grid border."""
    if not np.any(observed):
        return np.zeros(observed.shape, dtype=np.float32)
    padded = np.pad(observed.astype(bool), 1, mode="constant", constant_values=False)
    raw = distance_transform_edt(
        padded, sampling=(abs(grid.cell_size_y_m), abs(grid.cell_size_x_m))
    )[1:-1, 1:-1]
    half_cell = 0.5 * max(abs(grid.cell_size_x_m), abs(grid.cell_size_y_m))
    return np.where(observed, np.maximum(0.0, raw - half_cell), 0.0).astype(np.float32)


def compute_local_terrain_roughness(
    elevation_m: np.ndarray,
    terrain_valid_mask: np.ndarray,
    dem_native_gsd_m: float | None,
) -> tuple[np.ndarray, float | None]:
    """Compute local elevation standard deviation across a 3-cell (~6 m at 2 m/px) baseline; strict NaN on invalid."""
    if not np.any(terrain_valid_mask):
        return np.full_like(elevation_m, np.nan, dtype=np.float32), None

    def _strict_std(win: np.ndarray) -> float:
        if not np.all(np.isfinite(win)):
            return float("nan")
        return float(np.std(win))

    masked = np.where(terrain_valid_mask & np.isfinite(elevation_m), elevation_m.astype(np.float64), np.nan)
    rough = generic_filter(masked, _strict_std, size=3, mode="constant", cval=np.nan).astype(np.float32)
    baseline = round(float(3.0 * (dem_native_gsd_m or 2.0)), 3)
    return rough, baseline


def _mask_to_metric_polygons(
    mask: np.ndarray,
    grid: MetricAnalysisGrid,
    *,
    merge_union: bool = False,
) -> list[Polygon]:
    """Convert contiguous row runs of `mask` into pairwise-disjoint metric boxes (optionally unioned)."""
    if not np.any(mask):
        return []
    tr = grid.transform
    if np.all(mask):
        minx, miny, maxx, maxy = grid.bounds_projected_m
        return [box(minx, miny, maxx, maxy)]
    boxes: list[Polygon] = []
    for r in range(grid.height):
        row = mask[r]
        if not np.any(row):
            continue
        c = 0
        w = grid.width
        while c < w:
            if not row[c]:
                c += 1
                continue
            c_end = c + 1
            while c_end < w and row[c_end]:
                c_end += 1
            x0 = tr.c + c * tr.a
            x1 = tr.c + c_end * tr.a
            y_top = tr.f + r * tr.e
            y_bot = tr.f + (r + 1) * tr.e
            boxes.append(box(min(x0, x1), min(y_bot, y_top), max(x0, x1), max(y_bot, y_top)))
            c = c_end
    if not boxes or not merge_union:
        return boxes
    merged = unary_union(boxes)
    if merged.is_empty:
        return []
    if merged.geom_type == "Polygon":
        return [merged]
    if hasattr(merged, "geoms"):
        return [g for g in merged.geoms if isinstance(g, Polygon) and g.area > 0]
    return []


_SESSION_EVIDENCE_CACHE: dict[str, MissionEvidenceBundle] = {}


def assemble_mission_evidence_from_session(
    session: Any,
    *,
    min_hazardous_obstacle_m: float = 0.0,
) -> MissionEvidenceBundle:
    """Assemble immutable mission evidence from a completed Stage 03 `AnalysisSession` without rerunning AI."""
    haz = session.hazard_result
    ev = haz.evidence
    grid: MetricAnalysisGrid = ev.grid
    unc = session.uncertainty_result
    src = session.source_raster
    s02 = haz.analysis.stage02
    rev = session.revision_history.active_revision

    digest_src = json.dumps(
        {
            "aid": session.analysis_id,
            "rev": rev.revision_id,
            "digest": rev.catalogue_digest,
            "hver": int(session.manifest.get("hazards", {}).get("hazard_version", 1)),
            "min_obs": round(min_hazardous_obstacle_m, 4),
            "ev_key": ev.cache_key,
        },
        sort_keys=True,
    )
    ev_digest = hashlib.sha256(digest_src.encode("utf-8")).hexdigest()[:16]
    cached_bundle = _SESSION_EVIDENCE_CACHE.get(ev_digest)
    if cached_bundle is not None:
        return cached_bundle

    obs_ids: list[str] = []
    obs_polys: list[Polygon] = []
    for rec in rev.active_records:
        if rec.area_m2 is None or rec.feret_max_m is None:
            continue
        if float(rec.feret_max_m) + 1e-9 < min_hazardous_obstacle_m:
            continue
        poly = boulder_metric_polygon(rec, grid)
        if poly is not None and not poly.is_empty:
            obs_ids.append(rec.boulder_id)
            obs_polys.append(poly)

    obs_tree = STRtree(obs_polys) if obs_polys else None
    obs_mask = _rasterize_polygons_to_grid(obs_polys, grid) & grid.observed_mask
    if np.any(obs_mask):
        dist_obs = distance_transform_edt(~obs_mask, sampling=(abs(grid.cell_size_y_m), abs(grid.cell_size_x_m))).astype(np.float32)
    else:
        dist_obs = np.full((grid.height, grid.width), 1e6, dtype=np.float32)

    observed = grid.observed_mask.astype(bool)
    dist_edge = _compute_observed_edge_distance_m(observed, grid)
    obs_region_polys = _mask_to_metric_polygons(observed, grid, merge_union=True)
    observed_region_geom = unary_union(obs_region_polys) if obs_region_polys else Polygon()
    outside_polys = _mask_to_metric_polygons(~observed, grid, merge_union=False)

    haz_code_grid = (
        unc.propagation.propagated_hazard_grid
        if unc is not None
        else haz.classification.hazard_class_grid
    )
    high_code = HAZARD_CLASS_CODES["HIGH_MAPPED_HAZARD"]
    if unc is not None and hasattr(unc.propagation, "unknown_reason_flags_grid"):
        from science.uncertainty.explanations import UNKNOWN_REASON_BITS

        spatial_unk_bits = (
            UNKNOWN_REASON_BITS["SHADOW_SUSPECTED"]
            | UNKNOWN_REASON_BITS["LOW_LOCAL_CONTRAST"]
            | UNKNOWN_REASON_BITS["OBSERVATION_MISSING"]
            | UNKNOWN_REASON_BITS["TERRAIN_EVIDENCE_MISSING"]
        )
        unk_flags = unc.propagation.unknown_reason_flags_grid
        unknown_mask = ((unk_flags & spatial_unk_bits) != 0) | (~observed)
    else:
        unk_code = HAZARD_CLASS_CODES["UNKNOWN"]
        unknown_mask = (haz_code_grid == unk_code) | (~observed)
    unknown_polys = _mask_to_metric_polygons(unknown_mask, grid, merge_union=False)
    unknown_union = Polygon()
    unknown_tree = STRtree(unknown_polys) if unknown_polys else None
    if np.any(unknown_mask):
        dist_unk = distance_transform_edt(~unknown_mask, sampling=(abs(grid.cell_size_y_m), abs(grid.cell_size_x_m))).astype(np.float32)
    else:
        dist_unk = np.full((grid.height, grid.width), 1e6, dtype=np.float32)

    elev = ev.terrain.elevation_m.astype(np.float32)
    slope = ev.terrain.slope_deg.astype(np.float32)
    t_valid = ev.terrain.terrain_valid_mask.astype(bool) & np.isfinite(slope)
    rough, rough_base = compute_local_terrain_roughness(elev, t_valid, ev.terrain.dem_native_gsd_m)

    vis_clear_frac = 1.0
    if unc is not None and getattr(unc, "visibility", None) is not None:
        vis_sum = unc.visibility.summary or {}
        vis_clear_frac = float(vis_sum.get("clear_fraction", 1.0))

    obs_cov_frac = float(observed.sum()) / float(max(1, observed.size))
    det_supported = bool(unc.detectability.detectability_supported) if unc is not None else False
    empirical_recall: float | None = None
    if unc is not None and det_supported:
        # Look up matching physical band recall strictly when empirical support exists
        for band in getattr(unc.detectability, "band_records", ()):
            empirical_recall = float(band.recall) if getattr(band, "recall", None) is not None else empirical_recall

    heights_avail = any(r.height_m is not None for r in rev.active_records)

    bundle = MissionEvidenceBundle(
        analysis_id=session.analysis_id,
        revision_id=rev.revision_id,
        hazard_version=int(session.manifest.get("hazards", {}).get("hazard_version", 1)),
        evidence_digest=ev_digest,
        grid=grid,
        source_raster=src,
        min_hazardous_obstacle_m=float(min_hazardous_obstacle_m),
        mapped_obstacle_ids=tuple(obs_ids),
        mapped_obstacle_polys_m=tuple(obs_polys),
        obstacle_tree=obs_tree,
        mapped_obstacle_mask=obs_mask,
        distance_to_obstacle_m=dist_obs,
        observed_mask=observed,
        observed_region_poly_m=observed_region_geom,
        outside_observed_polys_m=tuple(outside_polys),
        unknown_evidence_mask=unknown_mask,
        unknown_union_m=unknown_union,
        unknown_polys_m=tuple(unknown_polys),
        unknown_tree=unknown_tree,
        distance_to_unknown_m=dist_unk,
        other_hazard_mask=(haz_code_grid == high_code),
        elevation_m=elev,
        slope_deg=slope,
        roughness_m=rough,
        terrain_valid_mask=t_valid,
        terrain_available=bool(ev.terrain.terrain_available),
        roughness_baseline_m=rough_base,
        g1_validated=bool(s02.scientifically_optimized),
        height_available=heights_avail,
        visibility_clear_fraction=vis_clear_frac,
        observed_coverage_fraction=obs_cov_frac,
        empirical_detectability_supported=det_supported,
        applicable_empirical_recall=empirical_recall,
        model_id=s02.model_id,
        checkpoint_sha256=s02.checkpoint_sha256,
        inference_profile=s02.profile_id,
        evidence_notes=(
            f"Assembled from revision {rev.revision_id} ({len(obs_polys)} obstacles >= {min_hazardous_obstacle_m:.2f} m).",
            "Known mapped obstacles and unknown terrain masks remain strictly independent.",
        ),
        distance_to_observed_edge_m=dist_edge,
    )
    if len(_SESSION_EVIDENCE_CACHE) >= 8:
        _SESSION_EVIDENCE_CACHE.pop(next(iter(_SESSION_EVIDENCE_CACHE)))
    _SESSION_EVIDENCE_CACHE[ev_digest] = bundle
    return bundle


def assemble_synthetic_mission_evidence(
    *,
    width_m: float,
    height_m: float,
    cell_size_m: float = 1.0,
    gsd_m_per_px: float = 0.6,
    obstacles: Sequence[tuple[str, Polygon]] = (),
    unknown_polys: Sequence[Polygon] = (),
    observed_mask: np.ndarray | None = None,
    slope_deg: np.ndarray | None = None,
    elevation_m: np.ndarray | None = None,
    terrain_available: bool = True,
    g1_validated: bool = True,
    height_available: bool = False,
    empirical_recall: float | None = 0.94,
    detectability_supported: bool = True,
) -> MissionEvidenceBundle:
    """Deterministic synthetic fixture builder for exact analytic geometry & A* verification (Tasks 32 & 33)."""
    cols = max(1, int(round(width_m / cell_size_m)))
    rows = max(1, int(round(height_m / cell_size_m)))
    tr = AffineTransform2D(float(cell_size_m), 0.0, 0.0, 0.0, -float(cell_size_m), float(height_m))
    obs_m = observed_mask.astype(bool) if observed_mask is not None else np.ones((rows, cols), dtype=bool)
    grid = MetricAnalysisGrid(
        width=cols,
        height=rows,
        cell_size_x_m=float(cell_size_m),
        cell_size_y_m=float(cell_size_m),
        transform=tr,
        bounds_projected_m=tr.bounds(cols, rows),
        crs=None,
        coordinate_system_mode="image_local",
        observed_mask=obs_m,
        coverage_fraction_grid=obs_m.astype(np.float32),
        cell_surface_area_m2=np.full((rows, cols), float(cell_size_m * cell_size_m), dtype=np.float64),
        native_imagery_gsd_m=float(gsd_m_per_px),
        native_dem_gsd_m=2.0 if terrain_available else None,
        grid_spacing_equals_resolving_capability=False,
        notes=("Analytic synthetic mission verification fixture (NOT lunar surface observation).",),
    )

    obs_ids = [oid for oid, _ in obstacles]
    obs_polys = [poly for _, poly in obstacles]
    obs_tree = STRtree(obs_polys) if obs_polys else None
    obs_ras = _rasterize_polygons_to_grid(obs_polys, grid) & obs_m
    if np.any(obs_ras):
        dist_obs = distance_transform_edt(~obs_ras, sampling=(cell_size_m, cell_size_m)).astype(np.float32)
    else:
        dist_obs = np.full((rows, cols), 1e6, dtype=np.float32)

    unk_ras = (~obs_m) | (_rasterize_polygons_to_grid(list(unknown_polys), grid) if unknown_polys else False)
    unk_poly_list: list[Polygon] = list(unknown_polys) + _mask_to_metric_polygons(~obs_m, grid, merge_union=False)
    unk_merged = Polygon()
    unk_tree = STRtree(unk_poly_list) if unk_poly_list else None
    if np.any(unk_ras):
        dist_unk = distance_transform_edt(~unk_ras, sampling=(cell_size_m, cell_size_m)).astype(np.float32)
    else:
        dist_unk = np.full((rows, cols), 1e6, dtype=np.float32)

    obs_region_polys = _mask_to_metric_polygons(obs_m, grid, merge_union=True)
    obs_region_geom = unary_union(obs_region_polys) if obs_region_polys else Polygon()

    if terrain_available:
        elev_arr = elevation_m.astype(np.float32) if elevation_m is not None else np.zeros((rows, cols), dtype=np.float32)
        slope_arr = slope_deg.astype(np.float32) if slope_deg is not None else np.zeros((rows, cols), dtype=np.float32)
        t_valid = np.isfinite(slope_arr)
        rough_arr, r_base = compute_local_terrain_roughness(elev_arr, t_valid, 2.0)
    else:
        elev_arr = np.full((rows, cols), np.nan, dtype=np.float32)
        slope_arr = np.full((rows, cols), np.nan, dtype=np.float32)
        rough_arr = np.full((rows, cols), np.nan, dtype=np.float32)
        t_valid = np.zeros((rows, cols), dtype=bool)
        r_base = None

    return MissionEvidenceBundle(
        analysis_id="synthetic_fixture",
        revision_id="rev_synthetic",
        hazard_version=1,
        evidence_digest=hashlib.sha256(f"{width_m}:{height_m}:{len(obs_ids)}:{len(unk_poly_list)}".encode()).hexdigest()[:16],
        grid=grid,
        source_raster=None,
        min_hazardous_obstacle_m=0.1,
        mapped_obstacle_ids=tuple(obs_ids),
        mapped_obstacle_polys_m=tuple(obs_polys),
        obstacle_tree=obs_tree,
        mapped_obstacle_mask=obs_ras,
        distance_to_obstacle_m=dist_obs,
        observed_mask=obs_m,
        observed_region_poly_m=obs_region_geom,
        outside_observed_polys_m=tuple(_mask_to_metric_polygons(~obs_m, grid)),
        unknown_evidence_mask=unk_ras,
        unknown_union_m=unk_merged,
        unknown_polys_m=tuple(unk_poly_list),
        unknown_tree=unk_tree,
        distance_to_unknown_m=dist_unk,
        other_hazard_mask=np.zeros((rows, cols), dtype=bool),
        elevation_m=elev_arr,
        slope_deg=slope_arr,
        roughness_m=rough_arr,
        terrain_valid_mask=t_valid,
        terrain_available=terrain_available,
        roughness_baseline_m=r_base,
        g1_validated=g1_validated,
        height_available=height_available,
        visibility_clear_fraction=1.0,
        observed_coverage_fraction=float(obs_m.mean()),
        empirical_detectability_supported=detectability_supported,
        applicable_empirical_recall=empirical_recall,
        model_id="synthetic_exact",
        checkpoint_sha256="synthetic",
        inference_profile="exact_fixture",
        evidence_notes=("Synthetic deterministic geometry validation fixture.",),
        distance_to_observed_edge_m=_compute_observed_edge_distance_m(obs_m, grid),
    )
