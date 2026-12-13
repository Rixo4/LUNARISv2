"""Stage 04D (LUNARIS STREAM) Visualization Registry, COG Builder, Point Inspection & Terrain Contract."""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any, Literal

import numpy as np
from fastapi import HTTPException, status
from PIL import Image
from shapely.geometry import Polygon

from backend.core.config import BackendSettings
from backend.database.spatial import query_boulder_spatial_shapely
from backend.services.analysis_service import AnalysisService
from backend.services.artifact_service import ArtifactService
from backend.services.colormap import (
    build_layer_legend,
    colorize_scientific_array,
    compute_style_hash,
)
from backend.services.science_service import ScienceCoordinatorService
from backend.services.tile_service import CachedTileService, TILE_SCHEME_VERSION, compute_zoom_levels
from backend.storage.base import ArtifactStorageBackend
from science.geospatial.crs import build_projection
from science.geospatial.geo_bridge import call_geo_bridge
from science.schemas.contracts import LOCKED_LUNAR_CRS, LOCKED_LUNAR_RADIUS_M, make_lunar_feature_collection

ALL_STAGE04D_LAYER_IDS: tuple[str, ...] = (
    "orthomosaic",
    "boulder_polygons",
    "boulder_centroids",
    "physical_diameter",
    "boulder_density",
    "rock_abundance",
    "obstacle_occupancy",
    "obstacle_clearance",
    "dem_elevation",
    "terrain_slope",
    "hazard_classification",
    "observation_coverage",
    "visibility_proxy",
    "detectability_status",
    "mission_compatibility",
    "unknown_reason_mask",
    "shadow_photometry",
    "population_model",
    "manual_review_overlay",
)


def _bounds_lonlat_from_crs(crs: Any, bounds_m: tuple[float, float, float, float]) -> list[float] | None:
    if crs is None:
        return None
    try:
        proj = build_projection(crs)
        xmin, ymin, xmax, ymax = bounds_m
        pts = [
            proj.xy_to_lonlat(xmin, ymin),
            proj.xy_to_lonlat(xmax, ymin),
            proj.xy_to_lonlat(xmax, ymax),
            proj.xy_to_lonlat(xmin, ymax),
        ]
        lons = [p[0] for p in pts]
        lats = [p[1] for p in pts]
        return [round(min(lons), 7), round(min(lats), 7), round(max(lons), 7), round(max(lats), 7)]
    except Exception:
        return None


class VisualizationService:
    """Unified Layer Registry, Tile Cache, COG Converter, Point Inspector & Cesium Terrain Contract."""

    def __init__(
        self,
        *,
        settings: BackendSettings,
        science_service: ScienceCoordinatorService,
        analysis_service: AnalysisService,
        artifact_service: ArtifactService,
        storage: ArtifactStorageBackend,
    ) -> None:
        self._settings = settings
        self._science = science_service
        self._analysis = analysis_service
        self._artifacts = artifact_service
        self._storage = storage
        self._tiles = CachedTileService(storage)
        self._spatial_cache: dict[tuple[Any, ...], dict[str, Any]] = {}

    def _artifact_version_tag(self, session: Any, analysis_id: str) -> str:
        row = self._analysis._require_row(analysis_id)
        rev = session.revision_history.active_revision.revision_id
        hver = int(row.get("hazard_version", 1))
        return f"{rev}:h{hver}"

    def _layer_array_spec(self, session: Any, layer_id: str) -> dict[str, Any]:
        """Extract underlying numeric array, mask, nodata, units & metadata for raster layers."""
        src = session.source_raster
        haz = session.hazard_result
        ev = haz.evidence
        grid = ev.grid
        unc = session.uncertainty_result
        dem_avail = session.dem is not None and ev.terrain.terrain_available

        if layer_id == "orthomosaic":
            rgb = src.to_rgb_uint8()
            arr = np.transpose(rgb, (2, 0, 1))
            return {
                "layer_type": "scientific_raster",
                "raster_kind": "continuous",
                "title": "Lunar Orthomosaic Imagery",
                "units": "DN (uint8 reflectance proxy)",
                "native_res_m": src.nominal_gsd_m_per_px,
                "vis_res_m": src.nominal_gsd_m_per_px,
                "width": src.width,
                "height": src.height,
                "bounds_m": list(src.bounds_projected_m) if src.bounds_projected_m else [0.0, 0.0, float(src.width), float(src.height)],
                "transform": src.transform,
                "nodata": None,
                "array": arr,
                "valid_mask": src.valid_mask,
                "palette": "grayscale",
                "availability": "AVAILABLE",
                "limitations": list(src.warnings) or ["Source imagery brightness is uncalibrated radiance/reflectance proxy."],
                "cog_supported": src.georeferenced,
            }

        grid_meta_base = {
            "width": grid.width,
            "height": grid.height,
            "bounds_m": list(grid.bounds_projected_m),
            "transform": grid.transform,
            "vis_res_m": grid.cell_size_x_m,
        }

        if layer_id == "physical_diameter":
            arr = np.where(np.isfinite(ev.obstacle_size.window_max_feret_m), ev.obstacle_size.window_max_feret_m, -9999.0).astype(np.float32)
            return {
                **grid_meta_base,
                "layer_type": "scientific_raster",
                "raster_kind": "continuous",
                "title": "Maximum Mapped Feret Obstacle Diameter (10 m Window)",
                "units": "metres",
                "native_res_m": src.nominal_gsd_m_per_px,
                "nodata": -9999.0,
                "array": arr,
                "valid_mask": grid.observed_mask & (arr != -9999.0),
                "palette": "inferno",
                "availability": "AVAILABLE_WITH_LIMITATIONS",
                "limitations": ["Horizontal Feret diameter of mapped candidates only; does NOT measure vertical height."],
                "cog_supported": True,
            }

        if layer_id == "boulder_density":
            arr = np.where(ev.density.coverage_sufficient_mask, ev.density.density_per_100m2, -9999.0).astype(np.float32)
            return {
                **grid_meta_base,
                "layer_type": "scientific_raster",
                "raster_kind": "continuous",
                "title": "Moving-Window Boulder Number Density",
                "units": "boulders / 100 m^2",
                "native_res_m": src.nominal_gsd_m_per_px,
                "nodata": -9999.0,
                "array": arr,
                "valid_mask": ev.density.coverage_sufficient_mask & np.isfinite(arr),
                "palette": "viridis",
                "availability": "AVAILABLE_WITH_LIMITATIONS",
                "limitations": ["Subject to Stage 02 detector recall limits (G1 NOT_PASSED)."],
                "cog_supported": True,
            }

        if layer_id == "rock_abundance":
            arr = np.where(ev.density.coverage_sufficient_mask, ev.abundance.window_rock_abundance_fraction, -9999.0).astype(np.float32)
            return {
                **grid_meta_base,
                "layer_type": "scientific_raster",
                "raster_kind": "continuous",
                "title": "Mapped Rock Area Fraction",
                "units": "fraction [0, 1]",
                "native_res_m": src.nominal_gsd_m_per_px,
                "nodata": -9999.0,
                "array": arr,
                "valid_mask": ev.density.coverage_sufficient_mask & np.isfinite(arr),
                "palette": "inferno",
                "availability": "AVAILABLE_WITH_LIMITATIONS",
                "limitations": ["Visible mapped rock fraction only; distinct from Diviner thermophysical total rock abundance."],
                "cog_supported": True,
            }

        if layer_id == "obstacle_occupancy":
            arr = ev.clearance.obstacle_occupancy.astype(np.uint8)
            return {
                **grid_meta_base,
                "layer_type": "scientific_raster",
                "raster_kind": "categorical",
                "title": "Mapped Boulder Obstacle Occupancy",
                "units": "categorical {0, 1}",
                "native_res_m": src.nominal_gsd_m_per_px,
                "nodata": 255,
                "array": arr,
                "valid_mask": grid.observed_mask,
                "palette": "discrete",
                "availability": "AVAILABLE_WITH_LIMITATIONS",
                "limitations": ["Binary footprint of mapped candidates; clearance does NOT guarantee sub-pixel safety."],
                "cog_supported": True,
            }

        if layer_id == "obstacle_clearance":
            arr = np.where(grid.observed_mask & np.isfinite(ev.clearance.available_clearance_m), ev.clearance.available_clearance_m, -9999.0).astype(np.float32)
            return {
                **grid_meta_base,
                "layer_type": "scientific_raster",
                "raster_kind": "continuous",
                "title": "Horizontal Clearance to Nearest Mapped Obstacle",
                "units": "metres",
                "native_res_m": src.nominal_gsd_m_per_px,
                "nodata": -9999.0,
                "array": arr,
                "valid_mask": grid.observed_mask & (arr != -9999.0),
                "palette": "clearance_cool",
                "availability": "AVAILABLE_WITH_LIMITATIONS",
                "limitations": ["Distance from mapped obstacles only; NOT certified obstacle-free terrain."],
                "cog_supported": True,
            }

        if layer_id == "dem_elevation":
            if not dem_avail or ev.terrain.elevation_m is None:
                return {
                    **grid_meta_base,
                    "layer_type": "terrain_elevation",
                    "raster_kind": "continuous",
                    "title": "Digital Elevation Model (Lunar Sphere Datum)",
                    "units": "metres (rel. R=1,737,400 m)",
                    "native_res_m": None,
                    "nodata": -9999.0,
                    "array": None,
                    "valid_mask": None,
                    "palette": "terrain",
                    "availability": "MISSING_REQUIRED_DATA",
                    "limitations": ["No registered DEM provided for this dataset."],
                    "cog_supported": False,
                }
            arr = np.where(ev.terrain.terrain_valid_mask & np.isfinite(ev.terrain.elevation_m), ev.terrain.elevation_m, -9999.0).astype(np.float32)
            return {
                **grid_meta_base,
                "layer_type": "terrain_elevation",
                "raster_kind": "continuous",
                "title": "Digital Elevation Model (Native 2 m Scale)",
                "units": "metres (rel. R=1,737,400 m)",
                "native_res_m": ev.terrain.dem_native_gsd_m,
                "nodata": -9999.0,
                "array": arr,
                "valid_mask": ev.terrain.terrain_valid_mask & (arr != -9999.0),
                "palette": "terrain",
                "availability": "AVAILABLE_WITH_LIMITATIONS",
                "limitations": [f"Native DEM resolution is {ev.terrain.dem_native_gsd_m} m/px; does NOT resolve individual boulders."],
                "cog_supported": True,
            }

        if layer_id == "terrain_slope":
            if not dem_avail or ev.terrain.slope_deg is None:
                return {
                    **grid_meta_base,
                    "layer_type": "terrain_elevation",
                    "raster_kind": "continuous",
                    "title": "Terrain Slope Gradient",
                    "units": "degrees",
                    "native_res_m": None,
                    "nodata": -9999.0,
                    "array": None,
                    "valid_mask": None,
                    "palette": "inferno",
                    "availability": "MISSING_REQUIRED_DATA",
                    "limitations": ["No registered DEM slope available for this dataset."],
                    "cog_supported": False,
                }
            arr = np.where(ev.terrain.terrain_valid_mask & np.isfinite(ev.terrain.slope_deg), ev.terrain.slope_deg, -9999.0).astype(np.float32)
            return {
                **grid_meta_base,
                "layer_type": "terrain_elevation",
                "raster_kind": "continuous",
                "title": "Terrain Slope Gradient (Native DEM Baseline)",
                "units": "degrees",
                "native_res_m": ev.terrain.dem_native_gsd_m,
                "nodata": -9999.0,
                "array": arr,
                "valid_mask": ev.terrain.terrain_valid_mask & (arr != -9999.0),
                "palette": "inferno",
                "availability": "AVAILABLE_WITH_LIMITATIONS",
                "limitations": [f"Derived at native DEM scale ({ev.terrain.dem_native_gsd_m} m/px); local micro-slopes unresolved."],
                "cog_supported": True,
            }

        if layer_id == "hazard_classification":
            h_grid = (unc.propagation.propagated_hazard_grid if unc is not None else haz.classification.hazard_class_grid).astype(np.uint8)
            return {
                **grid_meta_base,
                "layer_type": "scientific_raster",
                "raster_kind": "categorical",
                "title": "Dynamic Lunar Hazard Classification",
                "units": "categorical {0:LOW_MAPPED, 1:CAUTION, 2:HIGH_MAPPED, 3:UNKNOWN}",
                "native_res_m": src.nominal_gsd_m_per_px,
                "nodata": 255,
                "array": h_grid,
                "valid_mask": np.ones_like(h_grid, dtype=bool),
                "palette": "discrete",
                "availability": "AVAILABLE_WITH_LIMITATIONS",
                "limitations": ["Conservative detectability safeguard active (G1 NOT_PASSED); UNKNOWN stays grey."],
                "cog_supported": True,
            }

        if layer_id == "observation_coverage":
            arr = grid.observed_mask.astype(np.uint8)
            return {
                **grid_meta_base,
                "layer_type": "diagnostic",
                "raster_kind": "categorical",
                "title": "Valid Observation Coverage Mask",
                "units": "categorical {0:UNOBSERVED, 1:OBSERVED}",
                "native_res_m": src.nominal_gsd_m_per_px,
                "nodata": 255,
                "array": arr,
                "valid_mask": np.ones_like(arr, dtype=bool),
                "palette": "discrete",
                "availability": "AVAILABLE",
                "limitations": [],
                "cog_supported": True,
            }

        if layer_id == "visibility_proxy":
            if unc is None:
                return {
                    **grid_meta_base,
                    "layer_type": "diagnostic",
                    "raster_kind": "categorical",
                    "title": "Illumination Visibility Proxy",
                    "units": "categorical {0..3}",
                    "native_res_m": src.nominal_gsd_m_per_px,
                    "nodata": 255,
                    "array": None,
                    "valid_mask": None,
                    "palette": "discrete",
                    "availability": "NOT_AVAILABLE",
                    "limitations": [f"Not executed in mode='{session.request.mode}'; run scientific/research mode."],
                    "cog_supported": False,
                }
            arr = unc.visibility.visibility_proxy_grid.astype(np.uint8)
            return {
                **grid_meta_base,
                "layer_type": "diagnostic",
                "raster_kind": "categorical",
                "title": "Provisional Illumination Visibility Proxy",
                "units": "categorical {0:OUTSIDE, 1:CLEAR_PROXY, 2:LOW_CONTRAST, 3:DARK_SHADOW_CANDIDATE}",
                "native_res_m": src.nominal_gsd_m_per_px,
                "nodata": 255,
                "array": arr,
                "valid_mask": grid.observed_mask,
                "palette": "discrete",
                "availability": "AVAILABLE_WITH_LIMITATIONS",
                "limitations": ["Provisional image intensity/contrast proxy only; NOT a validated physical shadow mask."],
                "cog_supported": True,
            }

        if layer_id == "detectability_status":
            if unc is None:
                return {
                    **grid_meta_base,
                    "layer_type": "diagnostic",
                    "raster_kind": "categorical",
                    "title": "Resolution-Aware Detectability Status",
                    "units": "categorical {0..2}",
                    "native_res_m": src.nominal_gsd_m_per_px,
                    "nodata": 255,
                    "array": None,
                    "valid_mask": None,
                    "palette": "discrete",
                    "availability": "NOT_AVAILABLE",
                    "limitations": ["Requires scientific or research mode."],
                    "cog_supported": False,
                }
            arr = unc.propagation.detectability_status_grid.astype(np.uint8)
            return {
                **grid_meta_base,
                "layer_type": "diagnostic",
                "raster_kind": "categorical",
                "title": "Resolution-Aware Detectability Status",
                "units": "categorical {0:UNSUPPORTED, 1:BELOW_TARGET, 2:SUPPORTED}",
                "native_res_m": src.nominal_gsd_m_per_px,
                "nodata": 255,
                "array": arr,
                "valid_mask": np.ones_like(arr, dtype=bool),
                "palette": "discrete",
                "availability": "AVAILABLE_WITH_LIMITATIONS",
                "limitations": list(unc.detectability.reasons),
                "cog_supported": True,
            }

        if layer_id == "mission_compatibility":
            if unc is None:
                return {
                    **grid_meta_base,
                    "layer_type": "diagnostic",
                    "raster_kind": "categorical",
                    "title": "Mission Compatibility Map",
                    "units": "categorical {0:UNSUPPORTED..3:SUPPORTED}",
                    "native_res_m": src.nominal_gsd_m_per_px,
                    "nodata": 255,
                    "array": None,
                    "valid_mask": None,
                    "palette": "discrete",
                    "availability": "NOT_AVAILABLE",
                    "limitations": ["Requires scientific or research mode."],
                    "cog_supported": False,
                }
            arr = unc.compatibility.compatibility_grid.astype(np.uint8)
            return {
                **grid_meta_base,
                "layer_type": "diagnostic",
                "raster_kind": "categorical",
                "title": f"Mission Compatibility ({unc.compatibility.mission.mission_id})",
                "units": "categorical {0:UNSUPPORTED, 1:INSUFFICIENT_EVIDENCE, 2:LIMITED, 3:SUPPORTED}",
                "native_res_m": src.nominal_gsd_m_per_px,
                "nodata": 255,
                "array": arr,
                "valid_mask": np.ones_like(arr, dtype=bool),
                "palette": "discrete",
                "availability": "AVAILABLE_WITH_LIMITATIONS",
                "limitations": list(unc.compatibility.reasons),
                "cog_supported": True,
            }

        if layer_id == "unknown_reason_mask":
            raw_flags = unc.propagation.unknown_reason_flags_grid if unc is not None else haz.classification.reason_flags_grid
            arr = raw_flags.astype(np.uint32)
            return {
                **grid_meta_base,
                "layer_type": "diagnostic",
                "raster_kind": "bitmask",
                "title": "Machine-Readable Unknown-Reason Bitmask",
                "units": "uint32 bitflags",
                "native_res_m": src.nominal_gsd_m_per_px,
                "nodata": 0,
                "array": arr,
                "valid_mask": np.ones_like(arr, dtype=bool),
                "palette": "bitmask",
                "availability": "AVAILABLE",
                "limitations": ["Bitmask flags MUST NOT be interpolated (nearest-neighbor only)."],
                "cog_supported": True,
            }

        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown or non-raster layer_id: {layer_id}")

    def list_layers(self, analysis_id: str) -> dict[str, Any]:
        """Return complete 19-layer Visualization Registry with honest availability states."""
        session = self._science.ensure_session_loaded(analysis_id)
        row = self._analysis._require_row(analysis_id)
        rev = session.revision_history.active_revision
        hver = int(row.get("hazard_version", 1))
        art_ver = f"{rev.revision_id}:h{hver}"
        src = session.source_raster
        crs_id = src.crs.crs_id if src.crs else None
        coord_mode = src.coordinate_system_mode
        all_arts = self._artifacts.list_artifacts(analysis_id)
        cogs_by_name = {a["relative_name"]: a for a in all_arts if a["kind"].startswith("cog_")}

        layers: list[dict[str, Any]] = []
        # 1. Non-raster Vector & Domain Summary Layers
        ortho_bounds_m = list(src.bounds_projected_m) if src.bounds_projected_m else [0.0, 0.0, float(src.width), float(src.height)]
        ortho_lonlat = _bounds_lonlat_from_crs(src.crs, tuple(ortho_bounds_m)) if src.crs else None

        raster_layer_ids = (
            "orthomosaic",
            "physical_diameter",
            "boulder_density",
            "rock_abundance",
            "obstacle_occupancy",
            "obstacle_clearance",
            "dem_elevation",
            "terrain_slope",
            "hazard_classification",
            "observation_coverage",
            "visibility_proxy",
            "detectability_status",
            "mission_compatibility",
            "unknown_reason_mask",
        )
        for lid in raster_layer_ids:
            spec = self._layer_array_spec(session, lid)
            cog_art = cogs_by_name.get(f"cog/{lid}_cog.tif")
            zoom = compute_zoom_levels(spec["width"], spec["height"])
            b_ll = _bounds_lonlat_from_crs(src.crs, tuple(spec["bounds_m"])) if src.crs else None
            arr = spec["array"]
            vmin = vmax = None
            if arr is not None and spec["raster_kind"] == "continuous" and arr.ndim == 2:
                vm = spec["valid_mask"]
                if vm is not None and np.any(vm):
                    vmin = round(float(np.nanmin(arr[vm])), 5)
                    vmax = round(float(np.nanmax(arr[vm])), 5)
            layers.append(
                {
                    "layer_id": lid,
                    "title": spec["title"],
                    "layer_type": spec["layer_type"],
                    "raster_kind": spec["raster_kind"],
                    "availability_status": spec["availability"],
                    "units": spec["units"],
                    "crs_id": crs_id,
                    "coordinate_system_mode": coord_mode,
                    "native_resolution_m": spec["native_res_m"],
                    "visualization_resolution_m": spec["vis_res_m"],
                    "width_px": spec["width"],
                    "height_px": spec["height"],
                    "bounds_projected_m": spec["bounds_m"],
                    "bounds_lonlat_deg": b_ll,
                    "zoom_range": [zoom["min_zoom"], zoom["max_zoom"]] if spec["availability"].startswith("AVAILABLE") else None,
                    "tile_scheme_id": TILE_SCHEME_VERSION,
                    "artifact_version": art_ver,
                    "nodata_value": spec["nodata"],
                    "cog_available": cog_art is not None,
                    "cog_artifact_id": cog_art["artifact_id"] if cog_art else None,
                    "legend": build_layer_legend(lid, kind=spec["raster_kind"], units=spec["units"], palette=spec["palette"], vmin=vmin, vmax=vmax),
                    "limitations": spec["limitations"],
                    "provenance": {
                        "model_id": session.revision_history.baseline_analysis.stage02.model_id,
                        "checkpoint_sha256": session.revision_history.baseline_analysis.stage02.checkpoint_sha256,
                        "source_imagery_sha256": src.sha256,
                    },
                    "urls": {
                        "metadata": f"/v1/analyses/{analysis_id}/layers/{lid}/metadata",
                        "legend": f"/v1/analyses/{analysis_id}/layers/{lid}/legend",
                        "preview": f"/v1/analyses/{analysis_id}/layers/{lid}/preview",
                        "tiles_template": f"/v1/analyses/{analysis_id}/layers/{lid}/tiles/{{z}}/{{x}}/{{y}}",
                        "inspect": f"/v1/analyses/{analysis_id}/layers/{lid}/inspect",
                    },
                }
            )

        # Vector & Report Layers
        phot = session.photometry_summary or {}
        pop = session.population_summary or {}
        vector_specs = [
            (
                "boulder_polygons",
                "Mapped Boulder Segmentation Polygons",
                "vector",
                "vector",
                "AVAILABLE_WITH_LIMITATIONS",
                "metres / degrees",
                f"/v1/analyses/{analysis_id}/boulders/spatial",
                ["Authoritative measurement polygons; optional simplification is display-only."],
            ),
            (
                "boulder_centroids",
                "Mapped Boulder Centroids",
                "vector",
                "vector",
                "AVAILABLE_WITH_LIMITATIONS",
                "metres / degrees",
                f"/v1/analyses/{analysis_id}/boulders/spatial?geometry_mode=centroid",
                ["2D horizontal centroids only; heights remain null unless photometric/stereo available."],
            ),
            (
                "manual_review_overlay",
                "Human Verification Review Overlay",
                "vector",
                "vector",
                "AVAILABLE_WITH_LIMITATIONS" if rev.revision_number > 0 else "AVAILABLE",
                "categorical",
                f"/v1/analyses/{analysis_id}/boulders/spatial",
                ["Append-only manual verification state; human review confirmation != independent ground truth."],
            ),
            (
                "shadow_photometry",
                "Conditional Shadow Photometry Candidates",
                "diagnostic",
                "report",
                "MISSING_REQUIRED_DATA" if phot.get("solar_geometry_status") in ("SOLAR_GEOMETRY_UNAVAILABLE", "NOT_REQUESTED", None) else "EXPERIMENTAL",
                "metres",
                f"/v1/analyses/{analysis_id}/photometry",
                ["Solar geometry unavailable for blended Apollo 17 mosaic; heights preserved strictly null."],
            ),
            (
                "population_model",
                "Experimental Boulder Size-Frequency Model",
                "diagnostic",
                "report",
                "INSUFFICIENT_EVIDENCE" if pop else "NOT_AVAILABLE",
                "boulders / m^2",
                f"/v1/analyses/{analysis_id}/population",
                ["Descriptive SFD only; unresolved <0.3 m/px population estimates NOT validated."],
            ),
        ]
        for lid, title, ltype, rkind, avail, units, data_url, lims in vector_specs:
            layers.append(
                {
                    "layer_id": lid,
                    "title": title,
                    "layer_type": ltype,
                    "raster_kind": rkind,
                    "availability_status": avail,
                    "units": units,
                    "crs_id": crs_id,
                    "coordinate_system_mode": coord_mode,
                    "native_resolution_m": src.nominal_gsd_m_per_px,
                    "visualization_resolution_m": src.nominal_gsd_m_per_px,
                    "width_px": src.width,
                    "height_px": src.height,
                    "bounds_projected_m": ortho_bounds_m,
                    "bounds_lonlat_deg": ortho_lonlat,
                    "zoom_range": None,
                    "tile_scheme_id": TILE_SCHEME_VERSION,
                    "artifact_version": art_ver,
                    "nodata_value": None,
                    "cog_available": False,
                    "cog_artifact_id": None,
                    "legend": {"kind": rkind, "units": units},
                    "limitations": lims,
                    "provenance": {"revision_id": rev.revision_id, "source_imagery_sha256": src.sha256},
                    "urls": {"data": data_url, "metadata": f"/v1/analyses/{analysis_id}/layers/{lid}/metadata"},
                }
            )

        return {
            "analysis_id": analysis_id,
            "revision_id": rev.revision_id,
            "hazard_version": hver,
            "crs_id": crs_id or "image_local",
            "coordinate_system_mode": coord_mode,
            "tile_scheme_id": TILE_SCHEME_VERSION,
            "total_layers": len(layers),
            "layers": layers,
        }

    def get_layer_descriptor(self, analysis_id: str, layer_id: str) -> dict[str, Any]:
        reg = self.list_layers(analysis_id)
        for item in reg["layers"]:
            if item["layer_id"] == layer_id:
                return item
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown layer_id: {layer_id}")

    def get_layer_metadata(self, analysis_id: str, layer_id: str) -> dict[str, Any]:
        desc = self.get_layer_descriptor(analysis_id, layer_id)
        if desc["raster_kind"] in ("vector", "report"):
            return {**desc, "tile_scheme": None}
        return {
            **desc,
            "tile_scheme": compute_zoom_levels(desc["width_px"], desc["height_px"]),
        }

    def render_layer_preview_png(
        self,
        analysis_id: str,
        layer_id: str,
        *,
        palette: str | None = None,
        vmin: float | None = None,
        vmax: float | None = None,
        opacity: float = 0.90,
        highlight_min: float | None = None,
        highlight_max: float | None = None,
        max_dim: int = 512,
    ) -> tuple[bytes, bool]:
        session = self._science.ensure_session_loaded(analysis_id)
        row = self._analysis._require_row(analysis_id)
        rev_id = session.revision_history.active_revision.revision_id
        hver = int(row.get("hazard_version", 1))
        spec = self._layer_array_spec(session, layer_id)
        if spec["array"] is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Layer '{layer_id}' unavailable ({spec['availability']}): {'; '.join(spec['limitations'])}",
            )

        pal = palette or spec["palette"]
        style_hash = compute_style_hash(
            {"palette": pal, "vmin": vmin, "vmax": vmax, "opacity": opacity, "hl_min": highlight_min, "hl_max": highlight_max, "max_dim": max_dim}
        )
        cache_key = f"previews/{analysis_id}/{rev_id}/h{hver}/{layer_id}/{style_hash}.png"
        if self._storage.exists(cache_key):
            return self._storage.read_bytes(cache_key), True

        rgba = colorize_scientific_array(
            spec["array"],
            layer_id=layer_id,
            kind=spec["raster_kind"],
            valid_mask=spec["valid_mask"],
            nodata_value=spec["nodata"],
            palette=pal,
            vmin=vmin,
            vmax=vmax,
            opacity=opacity,
            highlight_min=highlight_min,
            highlight_max=highlight_max,
        )
        img = Image.fromarray(rgba, mode="RGBA")
        clamped = max(64, min(2048, int(max_dim)))
        if max(img.size) > clamped:
            resample = Image.Resampling.NEAREST if spec["raster_kind"] in ("categorical", "bitmask") else Image.Resampling.BILINEAR
            img.thumbnail((clamped, clamped), resample=resample)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        data = buf.getvalue()
        self._storage.put_bytes(cache_key, data, content_type="image/png")
        return data, False

    def render_layer_tile_png(
        self,
        analysis_id: str,
        layer_id: str,
        *,
        z: int,
        x: int,
        y: int,
        tile_size_px: int = 256,
        palette: str | None = None,
        vmin: float | None = None,
        vmax: float | None = None,
        opacity: float = 0.90,
        highlight_min: float | None = None,
        highlight_max: float | None = None,
    ) -> tuple[bytes, bool, str]:
        if tile_size_px > self._settings.max_tile_size_px or tile_size_px < 64:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Requested tile_size_px={tile_size_px} outside [64, {self._settings.max_tile_size_px}].",
            )
        session = self._science.ensure_session_loaded(analysis_id)
        row = self._analysis._require_row(analysis_id)
        rev_id = session.revision_history.active_revision.revision_id
        hver = int(row.get("hazard_version", 1))
        spec = self._layer_array_spec(session, layer_id)
        if spec["array"] is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Layer '{layer_id}' unavailable for tiling ({spec['availability']}).",
            )

        pal = palette or spec["palette"]
        style_hash = compute_style_hash(
            {"palette": pal, "vmin": vmin, "vmax": vmax, "opacity": opacity, "hl_min": highlight_min, "hl_max": highlight_max}
        )
        ckpt_sha = session.revision_history.baseline_analysis.stage02.checkpoint_sha256

        try:
            return self._tiles.get_or_render_tile(
                rgba_builder=lambda: colorize_scientific_array(
                    spec["array"],
                    layer_id=layer_id,
                    kind=spec["raster_kind"],
                    valid_mask=spec["valid_mask"],
                    nodata_value=spec["nodata"],
                    palette=pal,
                    vmin=vmin,
                    vmax=vmax,
                    opacity=opacity,
                    highlight_min=highlight_min,
                    highlight_max=highlight_max,
                ),
                analysis_id=analysis_id,
                revision_id=rev_id,
                hazard_version=hver,
                layer_id=layer_id,
                source_sha256=session.source_raster.sha256,
                checkpoint_sha256=ckpt_sha,
                style_hash=style_hash,
                z=z,
                x=x,
                y=y,
                tile_size_px=tile_size_px,
                is_categorical=(spec["raster_kind"] in ("categorical", "bitmask")),
            )
        except (ValueError, IndexError) as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    def generate_and_validate_cog(self, analysis_id: str, layer_id: str) -> dict[str, Any]:
        """Generate derived Cloud Optimized GeoTIFF via `.venv-geo` & validate exact numeric preservation."""
        session = self._science.ensure_session_loaded(analysis_id)
        row = self._analysis._require_row(analysis_id)
        rev_id = session.revision_history.active_revision.revision_id
        hver = int(row.get("hazard_version", 1))
        spec = self._layer_array_spec(session, layer_id)
        if spec["array"] is None or not spec.get("cog_supported"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"COG generation unsupported for layer '{layer_id}' ({spec['availability']}).",
            )

        arr = spec["array"]
        if arr.ndim == 2:
            arr = arr[np.newaxis, :, :]
        tf = spec["transform"]
        crs = session.source_raster.crs
        crs_str = (crs.wkt or crs.to_proj4()) if crs else None
        tf_vals = [tf.a, tf.b, tf.c, tf.d, tf.e, tf.f] if tf else [1.0, 0.0, 0.0, 0.0, -1.0, float(spec["height"])]

        fd_npz, npz_path = tempfile.mkstemp(prefix="lunaris_cog_in_", suffix=".npz")
        os.close(fd_npz)
        fd_out, out_tif = tempfile.mkstemp(prefix="lunaris_cog_out_", suffix=".tif")
        os.close(fd_out)
        try:
            np.savez(npz_path, array=arr)
            resp = call_geo_bridge(
                "convert_to_cog",
                {
                    "array_npz_path": npz_path,
                    "out_path": out_tif,
                    "layer_kind": spec["raster_kind"],
                    "crs_wkt": crs_str,
                    "transform": tf_vals,
                    "nodata": spec["nodata"],
                    "blocksize": 256,
                    "tags": {
                        "LUNARIS_LAYER_ID": layer_id,
                        "LUNARIS_UNITS": spec["units"],
                        "LUNARIS_REVISION_ID": rev_id,
                        "LUNARIS_HAZARD_VERSION": str(hver),
                    },
                },
                repo_root=self._settings.repo_root,
            )
            if not resp.ok:
                raise HTTPException(status_code=500, detail=f"COG conversion failed: {resp.error}")
            pub = self._artifacts.publish_file_artifact(
                analysis_id=analysis_id,
                revision_id=rev_id,
                hazard_version=hver,
                kind=f"cog_{spec['raster_kind']}",
                relative_name=f"cog/{layer_id}_cog.tif",
                src_path=Path(out_tif),
                media_type="image/tiff",
            )
            return {
                "analysis_id": analysis_id,
                "layer_id": layer_id,
                "artifact": pub,
                "validation": resp.result,
            }
        finally:
            for p in (npz_path, out_tif):
                if os.path.exists(p):
                    os.remove(p)

    def inspect_point(
        self,
        analysis_id: str,
        layer_id: str,
        *,
        row: int | None = None,
        col: int | None = None,
        lon_deg: float | None = None,
        lat_deg: float | None = None,
        px_x: float | None = None,
        px_y: float | None = None,
    ) -> dict[str, Any]:
        """Return full multi-layer scientific inspection without interpolating across missing terrain."""
        session = self._science.ensure_session_loaded(analysis_id)
        arow = self._analysis._require_row(analysis_id)
        rev = session.revision_history.active_revision
        hver = int(arow.get("hazard_version", 1))
        haz = session.hazard_result
        ev = haz.evidence
        grid = ev.grid
        src = session.source_raster
        unc = session.uncertainty_result

        if lon_deg is not None and lat_deg is not None:
            if grid.crs is None:
                raise HTTPException(status_code=400, detail="Cannot query lon/lat on image-local non-georeferenced analysis.")
            px_m, py_m = build_projection(grid.crs).lonlat_to_xy(float(lon_deg), float(lat_deg))
            cell = grid.projected_to_cell(px_m, py_m)
            if cell is None:
                raise HTTPException(status_code=404, detail="Requested lunar lon/lat lies outside analysis grid.")
            col, row = cell
        elif px_x is not None and px_y is not None:
            if grid.transform is None or src.transform is None:
                col = int(round(px_x / max(1e-9, src.width / grid.width)))
                row = int(round(px_y / max(1e-9, src.height / grid.height)))
            else:
                xm, ym = src.transform.forward(float(px_x), float(px_y))
                cell = grid.projected_to_cell(xm, ym)
                if cell is None:
                    raise HTTPException(status_code=404, detail="Requested image pixel lies outside analysis grid.")
                col, row = cell

        if row is None or col is None:
            raise HTTPException(status_code=400, detail="Supply (row, col), (lon_deg, lat_deg), or (px_x, px_y).")
        if not (0 <= row < grid.height and 0 <= col < grid.width):
            raise HTTPException(status_code=400, detail=f"Grid cell ({row}, {col}) out of bounds ({grid.height}, {grid.width}).")

        # Map grid cell center -> projected metres, lunar lon/lat, and source imagery pixel
        cx_m, cy_m = grid.transform.forward(float(col), float(row), offset="center") if grid.transform else (None, None)
        if src.transform and cx_m is not None and cy_m is not None:
            src_col_f, src_row_f = src.transform.inverse(cx_m, cy_m)
        else:
            src_col_f = float(col) * (src.width / max(1, grid.width))
            src_row_f = float(row) * (src.height / max(1, grid.height))
        src_col = int(max(0, min(src.width - 1, round(src_col_f))))
        src_row = int(max(0, min(src.height - 1, round(src_row_f))))
        ll_pt = list(build_projection(grid.crs).xy_to_lonlat(cx_m, cy_m)) if (grid.crs and cx_m is not None and cy_m is not None) else None

        base_cell = unc.explain_cell(row, col) if unc is not None else haz.explain_cell(row, col)
        observed = bool(grid.observed_mask[row, col])

        def _opt_float(arr: np.ndarray | None, mask: np.ndarray | None = None) -> float | None:
            if arr is None:
                return None
            if mask is not None and not bool(mask[row, col]):
                return None
            v = float(arr[row, col])
            return round(v, 5) if math.isfinite(v) else None

        spec = self._layer_array_spec(session, layer_id)
        focused_val: Any = None
        if spec["array"] is not None:
            if layer_id == "orthomosaic":
                focused_val = [int(src.to_rgb_uint8()[src_row, src_col, ch]) for ch in range(3)]
            elif spec["raster_kind"] in ("categorical", "bitmask"):
                v_i = int(spec["array"][row, col])
                focused_val = v_i if (spec["nodata"] is None or v_i != spec["nodata"]) else None
            else:
                focused_val = _opt_float(spec["array"], spec["valid_mask"])

        return {
            "analysis_id": analysis_id,
            "layer_id": layer_id,
            "artifact_version": f"{rev.revision_id}:h{hver}",
            "grid_cell": {"row": int(row), "col": int(col)},
            "imagery_pixel": {"col": src_col, "row": src_row},
            "projected_m": [round(cx_m, 4), round(cy_m, 4)] if cx_m is not None and cy_m is not None else None,
            "lunar_lon_lat_deg": [round(ll_pt[0], 7), round(ll_pt[1], 7)] if ll_pt else None,
            "crs_id": grid.crs.crs_id if grid.crs else "image_local",
            "focused_value": focused_val,
            "units": spec["units"],
            "native_resolution_m": spec["native_res_m"],
            "sampling_method": "nearest_grid_cell" if spec["raster_kind"] in ("categorical", "bitmask") else "exact_grid_cell",
            "measurements": {
                "hazard_classification": base_cell.get("hazard_classification"),
                "boulder_density_per_100m2": _opt_float(ev.density.density_per_100m2, ev.density.coverage_sufficient_mask),
                "max_mapped_diameter_m": _opt_float(ev.obstacle_size.window_max_feret_m, grid.observed_mask),
                "rock_abundance_fraction": _opt_float(ev.abundance.window_rock_abundance_fraction, ev.density.coverage_sufficient_mask),
                "mapped_clearance_m": _opt_float(ev.clearance.available_clearance_m, grid.observed_mask),
                "obstacle_occupancy": bool(ev.clearance.obstacle_occupancy[row, col]) if observed else None,
                "elevation_m": _opt_float(ev.terrain.elevation_m, ev.terrain.terrain_valid_mask) if ev.terrain.terrain_available else None,
                "slope_deg": _opt_float(ev.terrain.slope_deg, ev.terrain.terrain_valid_mask) if ev.terrain.terrain_available else None,
                "coverage_valid": observed,
                "visibility_status": int(unc.visibility.visibility_proxy_grid[row, col]) if (unc is not None and observed) else None,
                "detectability_status": int(unc.propagation.detectability_status_grid[row, col]) if unc is not None else None,
                "mission_compatibility": int(unc.compatibility.compatibility_grid[row, col]) if unc is not None else None,
            },
            "unknown_reason_flags": base_cell.get("reason_codes", []),
            "quality_flags": list(session.manifest.get("quality_flags") or []),
            "caveat": "Unavailable or unobserved terrain returns explicit null; never interpolated.",
        }

    def get_terrain_metadata(self, analysis_id: str) -> dict[str, Any]:
        session = self._science.ensure_session_loaded(analysis_id)
        ev = session.hazard_result.evidence
        dem = session.dem
        src = session.source_raster
        if not ev.terrain.terrain_available or dem is None or ev.terrain.elevation_m is None:
            return {
                "analysis_id": analysis_id,
                "available": False,
                "lunar_reference_radius_m": LOCKED_LUNAR_RADIUS_M,
                "crs_id": src.crs.crs_id if src.crs else "image_local",
                "native_dem_resolution_m": None,
                "resolves_individual_boulders": False,
                "limitations": ["No registered DEM provided for this analysis."],
            }
        valid = ev.terrain.terrain_valid_mask & np.isfinite(ev.terrain.elevation_m)
        emin = round(float(np.nanmin(ev.terrain.elevation_m[valid])), 3) if np.any(valid) else None
        emax = round(float(np.nanmax(ev.terrain.elevation_m[valid])), 3) if np.any(valid) else None
        smax = round(float(np.nanmax(ev.terrain.slope_deg[valid])), 3) if (ev.terrain.slope_deg is not None and np.any(valid)) else None
        return {
            "analysis_id": analysis_id,
            "available": True,
            "lunar_reference_radius_m": LOCKED_LUNAR_RADIUS_M,
            "vertical_datum": ev.terrain.vertical_datum,
            "crs_id": dem.crs.crs_id if dem.crs else LOCKED_LUNAR_CRS,
            "coordinate_system_mode": dem.coordinate_system_mode,
            "native_dem_dimensions_px": [dem.width, dem.height],
            "native_dem_resolution_m": ev.terrain.dem_native_gsd_m,
            "grid_dimensions_px": [ev.grid.width, ev.grid.height],
            "grid_spacing_m": [ev.grid.cell_size_x_m, ev.grid.cell_size_y_m],
            "bounds_projected_m": list(dem.bounds_projected_m or ev.grid.bounds_projected_m),
            "bounds_lonlat_deg": _bounds_lonlat_from_crs(dem.crs, tuple(dem.bounds_projected_m)) if (dem.crs and dem.bounds_projected_m) else None,
            "elevation_bounds_m": [emin, emax],
            "max_slope_deg": smax,
            "valid_terrain_fraction": round(float(valid.mean()), 6),
            "vertical_exaggeration_default": 1.0,
            "resolves_individual_boulders": False,
            "boulder_heights_fabricated": False,
            "limitations": [
                f"Native DEM resolution is {ev.terrain.dem_native_gsd_m} m/px; represents broad terrain gradients only and does NOT resolve individual boulders.",
                "Visualization vertical exaggeration must remain clearly separated from true physical elevation.",
            ],
        }

    def get_terrain_grid(self, analysis_id: str, *, stride: int = 1) -> dict[str, Any]:
        meta = self.get_terrain_metadata(analysis_id)
        if not meta["available"]:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Terrain DEM unavailable for this analysis.")
        session = self._science.ensure_session_loaded(analysis_id)
        dem = session.dem
        assert dem is not None
        step = max(1, min(16, int(stride)))
        arr = dem.data[0][::step, ::step]
        vm = dem.valid_mask[::step, ::step]
        grid_vals = [
            [
                round(float(arr[r, c]), 3) if (bool(vm[r, c]) and math.isfinite(float(arr[r, c]))) else None
                for c in range(arr.shape[1])
            ]
            for r in range(arr.shape[0])
        ]
        return {
            **meta,
            "source_product": "native_dem",
            "stride": step,
            "rows": arr.shape[0],
            "cols": arr.shape[1],
            "elevation_grid_m": grid_vals,
        }

    def query_boulders_spatial_filtered(
        self,
        analysis_id: str,
        *,
        limit: int = 500,
        offset: int = 0,
        min_confidence: float | None = None,
        min_diameter_m: float | None = None,
        max_diameter_m: float | None = None,
        diameter_metric: Literal["equivalent_diameter_m", "feret_max_m"] = "equivalent_diameter_m",
        review_status: str | None = None,
        quality_flag: str | None = None,
        bbox_px: tuple[float, float, float, float] | None = None,
        bbox_projected_m: tuple[float, float, float, float] | None = None,
        bbox_lonlat_deg: tuple[float, float, float, float] | None = None,
        near_point_m: tuple[float, float] | None = None,
        near_radius_m: float | None = None,
        geometry_mode: Literal["full", "centroid", "simplified"] = "full",
        simplify_tolerance_px: float = 1.5,
    ) -> dict[str, Any]:
        """Deliver filtered lunar vector boulders with optional display simplification (authoritative metrics untouched)."""
        session = self._science.ensure_session_loaded(analysis_id)
        rev = session.revision_history.active_revision
        cache_key = (
            analysis_id,
            rev.revision_id,
            limit,
            offset,
            min_confidence,
            min_diameter_m,
            max_diameter_m,
            diameter_metric,
            review_status,
            quality_flag,
            bbox_px,
            bbox_projected_m,
            bbox_lonlat_deg,
            near_point_m,
            near_radius_m,
            geometry_mode,
            simplify_tolerance_px,
        )
        cached_fc = self._spatial_cache.get(cache_key)
        if cached_fc is not None:
            return cached_fc
        # Step 1: Attribute filters
        filtered = self._analysis._filter_records(
            rev,
            min_confidence=min_confidence,
            min_diameter_m=min_diameter_m,
            max_diameter_m=max_diameter_m,
            diameter_metric=diameter_metric,
            quality_flag=quality_flag,
            review_status=review_status,
            bbox_px=bbox_px,
        )
        raw_dicts = [r.to_dict() for r in filtered]

        # Step 2: Spatial filters
        if bbox_projected_m is not None or near_point_m is not None:
            sp = query_boulder_spatial_shapely(
                raw_dicts,
                bbox=bbox_projected_m,
                near_point_xy=near_point_m,
                near_radius_m=near_radius_m,
                coord_space="projected_m",
                limit=len(raw_dicts) or 1,
                offset=0,
            )
            raw_dicts = sp["records"]
        if bbox_lonlat_deg is not None:
            sp2 = query_boulder_spatial_shapely(
                raw_dicts,
                bbox=bbox_lonlat_deg,
                coord_space="lunar_lonlat",
                limit=len(raw_dicts) or 1,
                offset=0,
            )
            raw_dicts = sp2["records"]

        total = len(raw_dicts)
        page = raw_dicts[offset : offset + limit]

        # Step 3: Build LunarFeatureCollection honoring geometry_mode
        src = session.source_raster
        feats: list[dict[str, Any]] = []
        for rec in page:
            ring_ll = rec.get("polygon_lunar_lon_lat_deg")
            cent_ll = rec.get("lunar_lon_lat_deg")
            geom: dict[str, Any] | None = None
            geom_precision = "authoritative_full"
            if geometry_mode == "centroid":
                geom = {"type": "Point", "coordinates": list(cent_ll)} if cent_ll else None
                geom_precision = "centroid_only"
            elif geometry_mode == "simplified":
                if ring_ll and len(ring_ll) >= 3:
                    poly = Polygon([(p[0], p[1]) for p in ring_ll])
                    # Convert approximate pixel tolerance into degrees cleanly when georeferenced
                    tol_deg = float(simplify_tolerance_px) * ((src.nominal_gsd_m_per_px or 0.6) / LOCKED_LUNAR_RADIUS_M) * (180.0 / math.pi)
                    simp = poly.simplify(max(1e-8, tol_deg), preserve_topology=True)
                    coords = [[round(c[0], 7), round(c[1], 7)] for c in simp.exterior.coords]
                    geom = {"type": "Polygon", "coordinates": [coords]}
                    geom_precision = "simplified_display_only"
            else:
                if ring_ll:
                    coords = [list(pt) for pt in ring_ll]
                    if coords[0] != coords[-1]:
                        coords.append(coords[0])
                    geom = {"type": "Polygon", "coordinates": [coords]}

            feats.append(
                {
                    "type": "Feature",
                    "id": rec["boulder_id"],
                    "geometry": geom,
                    "properties": {
                        "boulder_id": rec["boulder_id"],
                        "geometry_precision": geom_precision,
                        "authoritative_equivalent_diameter_m": rec.get("equivalent_diameter_m"),
                        "authoritative_feret_max_m": rec.get("feret_max_m"),
                        "authoritative_area_m2": rec.get("area_m2"),
                        "equivalent_diameter_m": rec.get("equivalent_diameter_m"),
                        "feret_max_m": rec.get("feret_max_m"),
                        "area_m2": rec.get("area_m2"),
                        "height_m": rec.get("height_m"),
                        "height_lower_m": ((rec.get("uncertainty") or {}).get("photometry") or {}).get("height_lower_m"),
                        "height_upper_m": ((rec.get("uncertainty") or {}).get("photometry") or {}).get("height_upper_m"),
                        "height_method": ((rec.get("uncertainty") or {}).get("photometry") or {}).get("height_method"),
                        "height_status": ((rec.get("uncertainty") or {}).get("photometry") or {}).get("height_status"),
                        "shadow_length_m": ((rec.get("uncertainty") or {}).get("photometry") or {}).get("shadow_length_m"),
                        "solar_incidence_deg": ((rec.get("uncertainty") or {}).get("photometry") or {}).get("solar_incidence_deg"),
                        "solar_elevation_deg": ((rec.get("uncertainty") or {}).get("photometry") or {}).get("solar_elevation_deg"),
                        "solar_azimuth_deg": ((rec.get("uncertainty") or {}).get("photometry") or {}).get("solar_azimuth_deg"),
                        "shadow_association_status": ((rec.get("uncertainty") or {}).get("photometry") or {}).get("shadow_association_status"),
                        "height_rejection_reason": ((rec.get("uncertainty") or {}).get("photometry") or {}).get("rejection_reason"),
                        "confidence_raw": rec.get("confidence_raw"),
                        "confidence_calibrated": rec.get("confidence_calibrated"),
                        **(
                            {
                                "pixel_centroid": rec.get("pixel_centroid"),
                                "polygon_px": rec.get("polygon_px"),
                            }
                            if geom is None
                            else {}
                        ),
                        "uncertainty_flags": list(rec.get("uncertainty_flags") or []),
                    },
                }
            )

        crs_info = src.crs.to_metadata_dict() if src.crs else {"crs_id": "image_local", "radius_m": LOCKED_LUNAR_RADIUS_M}
        fc = make_lunar_feature_collection(
            features=feats,
            crs_info=crs_info,
            provenance=session.manifest.get("provenance") or {},
            coordinate_system_mode=src.coordinate_system_mode,
        )
        fc["total_matched"] = total
        fc["limit"] = limit
        fc["offset"] = offset
        fc["geometry_mode"] = geometry_mode
        if len(self._spatial_cache) >= 64:
            self._spatial_cache.pop(next(iter(self._spatial_cache)))
        self._spatial_cache[cache_key] = fc
        return fc
