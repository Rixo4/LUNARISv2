"""Safe JSON + NPZ Persistent Scientific Evidence Cache with SHA-256 Validation (Stage 04E Task 06).

Zero pickle usage: all cached tensors use NumPy `.npz` (`allow_pickle=False`) paired with strict
JSON metadata and SHA-256 dependency digests. Any missing hash, corrupted checksum, or input
mismatch rejects the cache entry cleanly (`cache_hit=False`) and triggers full recomputation.
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from typing import Any

import numpy as np

from backend.infrastructure.storage import ArtifactStorageBackend
from science.geospatial.coordinates import AffineTransform2D
from science.geospatial.crs import LunarCRSDefinition
from science.geospatial.raster import RasterProduct
from science.geospatial.registration import CrossLayerRegistrationReport, MultiLayerRegistrationResult
from science.hazards.abundance import RockAbundanceResult
from science.hazards.clearance import ClearanceAnalysisResult
from science.hazards.density import MovingWindowDensityResult
from science.hazards.grid import MetricAnalysisGrid
from science.hazards.obstacle_size import ObstacleSizeIntensityResult
from science.hazards.pipeline import CachedEvidenceLayers
from science.hazards.terrain import TerrainEvidenceResult
from science.uncertainty.visibility import VisibilityAssessmentResult

CACHE_SCHEMA_VERSION = "stage04e-evidence-v1"


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def _bytes_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().lower()


def _serialize_crs(crs: LunarCRSDefinition | None) -> dict[str, Any] | None:
    if crs is None:
        return None
    return {
        "crs_id": crs.crs_id,
        "body": crs.body,
        "radius_m": crs.radius_m,
        "projection": crs.projection,
        "standard_parallel_1_deg": crs.standard_parallel_1_deg,
        "central_meridian_deg": crs.central_meridian_deg,
        "latitude_of_origin_deg": crs.latitude_of_origin_deg,
        "scale_factor": crs.scale_factor,
        "false_easting_m": crs.false_easting_m,
        "false_northing_m": crs.false_northing_m,
        "longitude_domain": crs.longitude_domain,
        "wkt": crs.wkt,
        "notes": list(crs.notes),
    }


def _deserialize_crs(raw: dict[str, Any] | None) -> LunarCRSDefinition | None:
    if raw is None:
        return None
    return LunarCRSDefinition(
        crs_id=raw["crs_id"],
        body=raw.get("body", "moon"),
        radius_m=float(raw["radius_m"]),
        projection=raw["projection"],
        standard_parallel_1_deg=float(raw["standard_parallel_1_deg"]),
        central_meridian_deg=float(raw["central_meridian_deg"]),
        latitude_of_origin_deg=float(raw["latitude_of_origin_deg"]),
        scale_factor=float(raw["scale_factor"]),
        false_easting_m=float(raw["false_easting_m"]),
        false_northing_m=float(raw["false_northing_m"]),
        longitude_domain=raw.get("longitude_domain", "planetocentric_east_[-180,180)"),
        wkt=raw.get("wkt"),
        notes=tuple(raw.get("notes") or ()),
    )


def _pack_npz(**arrays: np.ndarray | None) -> bytes:
    clean = {k: np.asarray(v) for k, v in arrays.items() if v is not None}
    buf = io.BytesIO()
    np.savez(buf, **clean)
    return buf.getvalue()


def _load_npz_verified(npz_bytes: bytes, expected_sha256: str) -> dict[str, np.ndarray]:
    actual = _bytes_sha256(npz_bytes)
    if actual != expected_sha256.lower():
        raise ValueError(f"Evidence cache NPZ SHA-256 mismatch: expected {expected_sha256[:12]}, got {actual[:12]}")
    with np.load(io.BytesIO(npz_bytes), allow_pickle=False) as archive:
        return {k: archive[k].copy() for k in archive.files}


class PersistentEvidenceCache:
    """Persists & verifies RasterProduct, Registration, and Stage 03C/03D spatial arrays cleanly."""

    def __init__(self, storage: ArtifactStorageBackend) -> None:
        self._storage = storage

    # ------------------------------------------------------------------ RasterProduct cache
    def save_raster(self, dataset_id: str, role_key: str, rp: RasterProduct) -> None:
        npz_bytes = _pack_npz(data=rp.data, valid_mask=rp.valid_mask.astype(np.uint8))
        meta = {
            "schema_version": CACHE_SCHEMA_VERSION,
            "sha256": rp.sha256.lower(),
            "npz_sha256": _bytes_sha256(npz_bytes),
            "tier": rp.tier,
            "georeferenced": rp.georeferenced,
            "coordinate_system_mode": rp.coordinate_system_mode,
            "width": rp.width,
            "height": rp.height,
            "count": rp.count,
            "dtypes": list(rp.dtypes),
            "nodata": rp.nodata,
            "crs": _serialize_crs(rp.crs),
            "transform": list(rp.transform.to_list()) if rp.transform else None,
            "gsd_x_m_per_px": rp.gsd_x_m_per_px,
            "gsd_y_m_per_px": rp.gsd_y_m_per_px,
            "bounds_projected_m": list(rp.bounds_projected_m) if rp.bounds_projected_m else None,
            "semantic_role": rp.semantic_role,
            "numeric_physical_values": rp.numeric_physical_values,
            "tags": dict(rp.tags),
            "stats": dict(rp.stats),
            "lbl_metadata": rp.lbl_metadata,
            "gcp_rmse_m": rp.gcp_rmse_m,
            "roundtrip_report": rp.roundtrip_report,
            "warnings": list(rp.warnings),
        }
        prefix = f"cache/rasters/{dataset_id}/{role_key}"
        self._storage.put_bytes(f"{prefix}.npz", npz_bytes)
        self._storage.put_bytes(f"{prefix}.json", json.dumps(meta, allow_nan=False).encode("utf-8"))

    def try_load_raster(self, dataset_id: str, role_key: str, source_path: Path) -> tuple[RasterProduct | None, str | None]:
        prefix = f"cache/rasters/{dataset_id}/{role_key}"
        if not (self._storage.exists(f"{prefix}.json") and self._storage.exists(f"{prefix}.npz")):
            return None, "cache_missing"
        try:
            meta = json.loads(self._storage.read_bytes(f"{prefix}.json").decode("utf-8"))
            if meta.get("schema_version") != CACHE_SCHEMA_VERSION:
                return None, "schema_version_mismatch"
            file_sha = compute_file_sha256(source_path)
            if file_sha != str(meta.get("sha256") or "").lower():
                return None, "source_file_sha256_mismatch"
            arrays = _load_npz_verified(self._storage.read_bytes(f"{prefix}.npz"), meta["npz_sha256"])
            bounds = tuple(float(v) for v in meta["bounds_projected_m"]) if meta.get("bounds_projected_m") else None
            rp = RasterProduct(
                path=source_path,
                sha256=meta["sha256"],
                tier=meta["tier"],
                georeferenced=bool(meta["georeferenced"]),
                coordinate_system_mode=meta["coordinate_system_mode"],
                width=int(meta["width"]),
                height=int(meta["height"]),
                count=int(meta["count"]),
                dtypes=tuple(meta["dtypes"]),
                data=arrays["data"],
                valid_mask=arrays["valid_mask"].astype(bool),
                nodata=meta.get("nodata"),
                crs=_deserialize_crs(meta.get("crs")),
                transform=AffineTransform2D.from_sequence(meta["transform"]) if meta.get("transform") else None,
                gsd_x_m_per_px=meta.get("gsd_x_m_per_px"),
                gsd_y_m_per_px=meta.get("gsd_y_m_per_px"),
                bounds_projected_m=(bounds[0], bounds[1], bounds[2], bounds[3]) if bounds else None,
                semantic_role=meta["semantic_role"],
                numeric_physical_values=bool(meta["numeric_physical_values"]),
                tags=dict(meta.get("tags") or {}),
                stats=dict(meta.get("stats") or {}),
                lbl_metadata=meta.get("lbl_metadata"),
                gcp_rmse_m=meta.get("gcp_rmse_m"),
                roundtrip_report=meta.get("roundtrip_report"),
                warnings=tuple(meta.get("warnings") or ()),
            )
            return rp, None
        except Exception as exc:
            return None, f"cache_validation_error:{type(exc).__name__}"

    # ------------------------------------------------------------------ Registration cache
    def save_registration(
        self,
        analysis_id: str,
        *,
        src_sha256: str,
        dem_sha256: str | None,
        cov_sha256: str | None,
        reg: MultiLayerRegistrationResult,
    ) -> None:
        npz_bytes = _pack_npz(
            dem_elevation_native_m=reg.dem_elevation_native_m,
            dem_valid_mask_native=reg.dem_valid_mask_native.astype(np.uint8),
            dem_slope_deg_native=reg.dem_slope_deg_native,
            dem_on_reference_grid_m=reg.dem_on_reference_grid_m,
            slope_on_reference_grid_deg=reg.slope_on_reference_grid_deg,
            coverage_on_reference_grid=(
                reg.coverage_on_reference_grid.astype(np.uint8)
                if reg.coverage_on_reference_grid is not None
                else None
            ),
        )
        meta = {
            "schema_version": CACHE_SCHEMA_VERSION,
            "src_sha256": src_sha256.lower(),
            "dem_sha256": dem_sha256.lower() if dem_sha256 else None,
            "cov_sha256": cov_sha256.lower() if cov_sha256 else None,
            "npz_sha256": _bytes_sha256(npz_bytes),
            "dem_native_gsd_m": reg.dem_native_gsd_m,
            "slope_source_note": reg.slope_source_note,
            "terrain_supports_boulder_height": reg.terrain_supports_boulder_height,
            "upsampling_adds_terrain_resolution": reg.upsampling_adds_terrain_resolution,
            "notes": list(reg.notes),
            "alignment_reports": {k: v.to_dict() for k, v in reg.alignment_reports.items()},
        }
        prefix = f"analyses/{analysis_id}/registration_cache"
        self._storage.put_bytes(f"{prefix}.npz", npz_bytes)
        self._storage.put_bytes(f"{prefix}.json", json.dumps(meta, allow_nan=False).encode("utf-8"))

    def try_load_registration(
        self,
        analysis_id: str,
        *,
        src_sha256: str,
        dem_sha256: str | None,
        cov_sha256: str | None,
    ) -> tuple[MultiLayerRegistrationResult | None, str | None]:
        prefix = f"analyses/{analysis_id}/registration_cache"
        if not (self._storage.exists(f"{prefix}.json") and self._storage.exists(f"{prefix}.npz")):
            return None, "registration_cache_missing"
        try:
            meta = json.loads(self._storage.read_bytes(f"{prefix}.json").decode("utf-8"))
            if meta.get("schema_version") != CACHE_SCHEMA_VERSION:
                return None, "schema_version_mismatch"
            if meta.get("src_sha256") != src_sha256.lower():
                return None, "src_sha256_mismatch"
            if meta.get("dem_sha256") != (dem_sha256.lower() if dem_sha256 else None):
                return None, "dem_sha256_mismatch"
            if meta.get("cov_sha256") != (cov_sha256.lower() if cov_sha256 else None):
                return None, "cov_sha256_mismatch"
            arrays = _load_npz_verified(self._storage.read_bytes(f"{prefix}.npz"), meta["npz_sha256"])
            reports: dict[str, CrossLayerRegistrationReport] = {}
            for rk, rv in (meta.get("alignment_reports") or {}).items():
                ob = tuple(float(x) for x in rv["overlap_bounds_m"]) if rv.get("overlap_bounds_m") else None
                reports[rk] = CrossLayerRegistrationReport(
                    reference_path=rv["reference_path"],
                    target_path=rv["target_path"],
                    crs_equivalent=bool(rv["crs_equivalent"]),
                    overlaps=bool(rv["overlaps"]),
                    origin_dx_m=float(rv["origin_dx_m"]),
                    origin_dy_m=float(rv["origin_dy_m"]),
                    origin_offset_m=float(rv["origin_offset_m"]),
                    overlap_bounds_m=(ob[0], ob[1], ob[2], ob[3]) if ob else None,
                    overlap_width_m=float(rv["overlap_width_m"]),
                    overlap_height_m=float(rv["overlap_height_m"]),
                    overlap_fraction_of_reference=float(rv["overlap_fraction_of_reference"]),
                    gsd_ratio_x=float(rv["gsd_ratio_x"]),
                    gsd_ratio_y=float(rv["gsd_ratio_y"]),
                    aligned_within_tol=bool(rv["aligned_within_tol"]),
                    tolerance_m=float(rv["tolerance_m"]),
                )
            reg = MultiLayerRegistrationResult(
                alignment_reports=reports,
                dem_native_gsd_m=float(meta["dem_native_gsd_m"]),
                dem_elevation_native_m=arrays["dem_elevation_native_m"],
                dem_valid_mask_native=arrays["dem_valid_mask_native"].astype(bool),
                dem_slope_deg_native=arrays["dem_slope_deg_native"],
                dem_on_reference_grid_m=arrays.get("dem_on_reference_grid_m"),
                slope_on_reference_grid_deg=arrays.get("slope_on_reference_grid_deg"),
                coverage_on_reference_grid=(
                    arrays["coverage_on_reference_grid"].astype(bool)
                    if "coverage_on_reference_grid" in arrays
                    else None
                ),
                slope_source_note=meta["slope_source_note"],
                terrain_supports_boulder_height=bool(meta["terrain_supports_boulder_height"]),
                upsampling_adds_terrain_resolution=bool(meta["upsampling_adds_terrain_resolution"]),
                notes=tuple(meta.get("notes") or ()),
            )
            return reg, None
        except Exception as exc:
            return None, f"registration_cache_error:{type(exc).__name__}"

    # ------------------------------------------------------------------ Stage 03C + 03D Evidence cache
    def save_evidence_layers(
        self,
        *,
        analysis_id: str,
        revision_id: str,
        catalogue_digest: str,
        grid_key: str,
        evidence: CachedEvidenceLayers,
        visibility_key: str | None = None,
        visibility: VisibilityAssessmentResult | None = None,
    ) -> None:
        g = evidence.grid
        d = evidence.density
        a = evidence.abundance
        o = evidence.obstacle_size
        c = evidence.clearance
        t = evidence.terrain

        arr_kwargs: dict[str, np.ndarray | None] = {
            "grid_observed_mask": g.observed_mask.astype(np.uint8),
            "grid_coverage_fraction": g.coverage_fraction_grid,
            "grid_cell_surface_area_m2": g.cell_surface_area_m2,
            "density_centroid_count": d.centroid_count_grid,
            "density_window_count": d.window_boulder_count,
            "density_window_valid_area_m2": d.window_valid_area_m2,
            "density_window_cov_fraction": d.window_coverage_fraction,
            "density_cov_sufficient": d.coverage_sufficient_mask.astype(np.uint8),
            "density_per_m2": d.density_per_m2,
            "density_per_100m2": d.density_per_100m2,
            "density_per_km2": d.density_per_km2,
            "abund_cell_area_m2": a.cell_mapped_rock_area_m2,
            "abund_window_fraction": a.window_rock_abundance_fraction,
            "abund_window_percent": a.window_rock_abundance_percent,
            "obs_cell_max_equiv": o.cell_max_equiv_diameter_m,
            "obs_cell_max_feret": o.cell_max_feret_m,
            "obs_win_max_equiv": o.window_max_equiv_diameter_m,
            "obs_win_max_feret": o.window_max_feret_m,
            "obs_unmasked_max_equiv": o.observed_window_max_equiv_m,
            "obs_unmasked_max_feret": o.observed_window_max_feret_m,
            "obs_win_max_plus_unc": o.window_max_diameter_plus_uncertainty_m,
            "obs_win_mean_diam": o.window_mean_diameter_m,
            "clr_occupancy": c.obstacle_occupancy,
            "clr_dist_obstacle_m": c.distance_to_obstacle_m,
            "clr_dist_unknown_m": c.distance_to_unknown_m,
            "clr_available_m": c.available_clearance_m,
            "terr_elevation_m": t.elevation_m,
            "terr_slope_deg": t.slope_deg,
            "terr_valid_mask": t.terrain_valid_mask.astype(np.uint8),
        }
        if visibility is not None:
            arr_kwargs.update(
                {
                    "vis_proxy_native": visibility.visibility_proxy_native,
                    "vis_proxy_grid": visibility.visibility_proxy_grid,
                    "vis_quality_grid": visibility.visibility_quality_grid,
                    "vis_contrast_grid": visibility.local_contrast_grid,
                }
            )
        npz_bytes = _pack_npz(**arr_kwargs)

        meta: dict[str, Any] = {
            "schema_version": CACHE_SCHEMA_VERSION,
            "analysis_id": analysis_id,
            "revision_id": revision_id,
            "catalogue_digest": catalogue_digest,
            "evidence_cache_key": evidence.cache_key,
            "grid_key": grid_key,
            "visibility_key": visibility_key,
            "npz_sha256": _bytes_sha256(npz_bytes),
            "grid": {
                "width": g.width,
                "height": g.height,
                "cell_size_x_m": g.cell_size_x_m,
                "cell_size_y_m": g.cell_size_y_m,
                "transform": list(g.transform.to_list()),
                "bounds_projected_m": list(g.bounds_projected_m),
                "crs": _serialize_crs(g.crs),
                "coordinate_system_mode": g.coordinate_system_mode,
                "native_imagery_gsd_m": g.native_imagery_gsd_m,
                "native_dem_gsd_m": g.native_dem_gsd_m,
                "grid_spacing_equals_resolving_capability": g.grid_spacing_equals_resolving_capability,
                "notes": list(g.notes),
            },
            "density": {
                "window_width_m": d.window_width_m,
                "window_height_m": d.window_height_m,
                "window_cells_x": d.window_cells_x,
                "window_cells_y": d.window_cells_y,
                "nominal_window_area_m2": d.nominal_window_area_m2,
                "min_valid_coverage_fraction": d.min_valid_coverage_fraction,
                "accepted_boulder_count": d.accepted_boulder_count,
                "runtime_ms": d.runtime_ms,
                "summary": d.summary,
            },
            "abundance": {
                "total_mapped_rock_area_m2": a.total_mapped_rock_area_m2,
                "total_unioned_polygon_count": a.total_unioned_polygon_count,
                "total_observed_area_m2": a.total_observed_area_m2,
                "global_mapped_rock_fraction": a.global_mapped_rock_fraction,
                "global_mapped_rock_percent": a.global_mapped_rock_percent,
                "runtime_ms": a.runtime_ms,
                "distinction_note": a.distinction_note,
                "summary": a.summary,
            },
            "obstacle_size": {
                "size_band_counts": o.size_band_counts,
                "below_5px_accepted_count": o.below_5px_accepted_count,
                "runtime_ms": o.runtime_ms,
                "caveat": o.caveat,
                "summary": o.summary,
            },
            "clearance": {
                "obstacle_buffer_m": c.obstacle_buffer_m,
                "proven_obstacle_free_terrain": c.proven_obstacle_free_terrain,
                "validation_vs_exact": c.validation_vs_exact,
                "runtime_ms": c.runtime_ms,
                "note": c.note,
            },
            "terrain": {
                "terrain_available": t.terrain_available,
                "dem_native_gsd_m": t.dem_native_gsd_m,
                "vertical_datum": t.vertical_datum,
                "boulder_height_available": t.boulder_height_available,
                "runtime_ms": t.runtime_ms,
                "notes": list(t.notes),
                "summary": t.summary,
            },
            "build_runtime_ms": evidence.build_runtime_ms,
        }
        if visibility is not None:
            meta["visibility"] = {
                "is_provisional_proxy": visibility.is_provisional_proxy,
                "candidate_shadow_component_count": visibility.candidate_shadow_component_count,
                "adaptive_dark_threshold_dn": visibility.adaptive_dark_threshold_dn,
                "adaptive_contrast_threshold_std": visibility.adaptive_contrast_threshold_std,
                "runtime_ms": visibility.runtime_ms,
                "caveat": visibility.caveat,
                "summary": visibility.summary,
            }

        prefix = f"analyses/{analysis_id}/revisions/{revision_id}/evidence_cache"
        self._storage.put_bytes(f"{prefix}.npz", npz_bytes)
        self._storage.put_bytes(f"{prefix}.json", json.dumps(meta, allow_nan=False).encode("utf-8"))

    def try_load_evidence_layers(
        self,
        *,
        analysis_id: str,
        revision_id: str,
        expected_catalogue_digest: str,
    ) -> tuple[dict[str, Any] | None, str | None]:
        prefix = f"analyses/{analysis_id}/revisions/{revision_id}/evidence_cache"
        if not (self._storage.exists(f"{prefix}.json") and self._storage.exists(f"{prefix}.npz")):
            return None, "evidence_cache_missing"
        try:
            meta = json.loads(self._storage.read_bytes(f"{prefix}.json").decode("utf-8"))
            if meta.get("schema_version") != CACHE_SCHEMA_VERSION:
                return None, "schema_version_mismatch"
            if meta.get("catalogue_digest") != expected_catalogue_digest:
                return None, "catalogue_digest_mismatch"
            arr = _load_npz_verified(self._storage.read_bytes(f"{prefix}.npz"), meta["npz_sha256"])

            gm = meta["grid"]
            gb = gm["bounds_projected_m"]
            grid = MetricAnalysisGrid(
                width=int(gm["width"]),
                height=int(gm["height"]),
                cell_size_x_m=float(gm["cell_size_x_m"]),
                cell_size_y_m=float(gm["cell_size_y_m"]),
                transform=AffineTransform2D.from_sequence(gm["transform"]),
                bounds_projected_m=(float(gb[0]), float(gb[1]), float(gb[2]), float(gb[3])),
                crs=_deserialize_crs(gm.get("crs")),
                coordinate_system_mode=gm["coordinate_system_mode"],
                observed_mask=arr["grid_observed_mask"].astype(bool),
                coverage_fraction_grid=arr["grid_coverage_fraction"],
                cell_surface_area_m2=arr["grid_cell_surface_area_m2"],
                native_imagery_gsd_m=gm.get("native_imagery_gsd_m"),
                native_dem_gsd_m=gm.get("native_dem_gsd_m"),
                grid_spacing_equals_resolving_capability=bool(gm["grid_spacing_equals_resolving_capability"]),
                notes=tuple(gm.get("notes") or ()),
            )
            dm = meta["density"]
            density = MovingWindowDensityResult(
                window_width_m=float(dm["window_width_m"]),
                window_height_m=float(dm["window_height_m"]),
                window_cells_x=int(dm["window_cells_x"]),
                window_cells_y=int(dm["window_cells_y"]),
                nominal_window_area_m2=float(dm["nominal_window_area_m2"]),
                min_valid_coverage_fraction=float(dm["min_valid_coverage_fraction"]),
                accepted_boulder_count=int(dm["accepted_boulder_count"]),
                centroid_count_grid=arr["density_centroid_count"],
                window_boulder_count=arr["density_window_count"],
                window_valid_area_m2=arr["density_window_valid_area_m2"],
                window_coverage_fraction=arr["density_window_cov_fraction"],
                coverage_sufficient_mask=arr["density_cov_sufficient"].astype(bool),
                density_per_m2=arr["density_per_m2"],
                density_per_100m2=arr["density_per_100m2"],
                density_per_km2=arr["density_per_km2"],
                runtime_ms=float(dm["runtime_ms"]),
                summary=dict(dm.get("summary") or {}),
            )
            am = meta["abundance"]
            abundance = RockAbundanceResult(
                cell_mapped_rock_area_m2=arr["abund_cell_area_m2"],
                window_rock_abundance_fraction=arr["abund_window_fraction"],
                window_rock_abundance_percent=arr["abund_window_percent"],
                total_mapped_rock_area_m2=float(am["total_mapped_rock_area_m2"]),
                total_unioned_polygon_count=int(am["total_unioned_polygon_count"]),
                total_observed_area_m2=float(am["total_observed_area_m2"]),
                global_mapped_rock_fraction=float(am["global_mapped_rock_fraction"]),
                global_mapped_rock_percent=float(am["global_mapped_rock_percent"]),
                runtime_ms=float(am["runtime_ms"]),
                distinction_note=am["distinction_note"],
                summary=dict(am.get("summary") or {}),
            )
            om = meta["obstacle_size"]
            obstacle_size = ObstacleSizeIntensityResult(
                cell_max_equiv_diameter_m=arr["obs_cell_max_equiv"],
                cell_max_feret_m=arr["obs_cell_max_feret"],
                window_max_equiv_diameter_m=arr["obs_win_max_equiv"],
                window_max_feret_m=arr["obs_win_max_feret"],
                observed_window_max_equiv_m=arr["obs_unmasked_max_equiv"],
                observed_window_max_feret_m=arr["obs_unmasked_max_feret"],
                window_max_diameter_plus_uncertainty_m=arr["obs_win_max_plus_unc"],
                window_mean_diameter_m=arr["obs_win_mean_diam"],
                size_band_counts=dict(om["size_band_counts"]),
                below_5px_accepted_count=int(om["below_5px_accepted_count"]),
                runtime_ms=float(om["runtime_ms"]),
                caveat=om["caveat"],
                summary=dict(om.get("summary") or {}),
            )
            cm = meta["clearance"]
            clearance = ClearanceAnalysisResult(
                obstacle_occupancy=arr["clr_occupancy"],
                distance_to_obstacle_m=arr["clr_dist_obstacle_m"],
                distance_to_unknown_m=arr["clr_dist_unknown_m"],
                available_clearance_m=arr["clr_available_m"],
                obstacle_buffer_m=float(cm["obstacle_buffer_m"]),
                proven_obstacle_free_terrain=bool(cm["proven_obstacle_free_terrain"]),
                validation_vs_exact=dict(cm["validation_vs_exact"]),
                runtime_ms=float(cm["runtime_ms"]),
                note=cm["note"],
            )
            tm = meta["terrain"]
            terrain = TerrainEvidenceResult(
                elevation_m=arr["terr_elevation_m"],
                slope_deg=arr["terr_slope_deg"],
                terrain_valid_mask=arr["terr_valid_mask"].astype(bool),
                terrain_available=bool(tm["terrain_available"]),
                dem_native_gsd_m=tm.get("dem_native_gsd_m"),
                vertical_datum=tm["vertical_datum"],
                boulder_height_available=bool(tm["boulder_height_available"]),
                runtime_ms=float(tm["runtime_ms"]),
                notes=tuple(tm.get("notes") or ()),
                summary=dict(tm.get("summary") or {}),
            )
            evidence = CachedEvidenceLayers(
                cache_key=meta["evidence_cache_key"],
                detection_revision=revision_id,
                grid=grid,
                density=density,
                abundance=abundance,
                obstacle_size=obstacle_size,
                clearance=clearance,
                terrain=terrain,
                build_runtime_ms=float(meta["build_runtime_ms"]),
            )
            visibility = None
            if "visibility" in meta and "vis_proxy_grid" in arr:
                vm = meta["visibility"]
                visibility = VisibilityAssessmentResult(
                    is_provisional_proxy=bool(vm["is_provisional_proxy"]),
                    visibility_proxy_native=arr["vis_proxy_native"],
                    visibility_proxy_grid=arr["vis_proxy_grid"],
                    visibility_quality_grid=arr["vis_quality_grid"],
                    local_contrast_grid=arr["vis_contrast_grid"],
                    candidate_shadow_component_count=int(vm["candidate_shadow_component_count"]),
                    adaptive_dark_threshold_dn=float(vm["adaptive_dark_threshold_dn"]),
                    adaptive_contrast_threshold_std=float(vm["adaptive_contrast_threshold_std"]),
                    runtime_ms=float(vm["runtime_ms"]),
                    caveat=vm["caveat"],
                    summary=dict(vm.get("summary") or {}),
                )
            return {
                "grid_key": meta["grid_key"],
                "evidence_cache_key": evidence.cache_key,
                "evidence": evidence,
                "visibility_key": meta.get("visibility_key"),
                "visibility": visibility,
            }, None
        except Exception as exc:
            return None, f"evidence_cache_error:{type(exc).__name__}"
