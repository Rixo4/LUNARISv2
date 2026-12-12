"""AI-assisted lunar image localization, manual spatial registration, and Discovery Atlas APIs."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from backend.api.dependencies import (
    AppContainer,
    authorize_dataset_access,
    get_container,
    require_mutation_access,
    require_read_access,
)
from backend.core.security import validate_safe_identifier
from science.localization.atlas import (
    LUNAR_SURFACE_AREA_M2,
    compute_unique_mapped_area_m2,
    delete_discovery_registration_db,
    list_discovery_registrations_db,
    migrate_legacy_json_if_needed,
    pixel_to_lonlat,
    upsert_discovery_registration,
)
from science.localization.pipeline import LunarLocalizationPipeline, compute_manual_registration
from science.localization.tiles import EMPTY_TILE_PNG, DiscoveryTileEngine, get_wac_tile_bytes

router = APIRouter(prefix="/v1/localization", tags=["localization"])

_PIPELINE = LunarLocalizationPipeline()
_TILE_ENGINE = DiscoveryTileEngine()


class ControlPointInput(BaseModel):
    query_x: float
    query_y: float
    ref_lon: float
    ref_lat: float


class ManualTransformInput(BaseModel):
    offset_x_frac: float = Field(default=0.0, ge=-0.5, le=0.5)
    offset_y_frac: float = Field(default=0.0, ge=-0.5, le=0.5)
    scale: float = Field(default=0.35, ge=0.05, le=2.0)
    rotation_deg: float = Field(default=0.0, ge=-180.0, le=180.0)


class ManualRegistrationRequest(BaseModel):
    region_id: str = Field(min_length=1, max_length=64)
    control_points: list[ControlPointInput] | None = None
    transform: ManualTransformInput | None = None


def _db_path(container: AppContainer) -> Path:
    dbp = Path(container.settings.sqlite_db_path)
    legacy = Path(container.settings.runtime_data_dir) / "discovery_registrations.json"
    migrate_legacy_json_if_needed(dbp, legacy)
    return dbp


def _load_registrations(container: AppContainer) -> dict[str, dict[str, Any]]:
    with sqlite3.connect(str(_db_path(container))) as conn:
        items = list_discovery_registrations_db(conn)
    return {item["dataset_id"]: item for item in items}


def _save_registration(container: AppContainer, dataset_id: str, record: dict[str, Any]) -> None:
    record["dataset_id"] = dataset_id
    with sqlite3.connect(str(_db_path(container))) as conn:
        upsert_discovery_registration(conn, record)


def _latest_non_demo_analyses_by_dataset(
    conn: sqlite3.Connection,
) -> tuple[dict[str, dict[str, Any]], set[str]]:
    rows = conn.execute(
        """
        SELECT analysis_id, dataset_id, active_revision_id, hazard_version,
               execution_state, is_demonstration, created_utc, updated_utc
        FROM analyses
        ORDER BY updated_utc DESC
        """
    ).fetchall()
    latest: dict[str, dict[str, Any]] = {}
    analyzed_datasets: set[str] = set()
    for r in rows:
        ds_id = r[1]
        is_demo = bool(r[5]) or ds_id == "apollo17"
        if is_demo:
            continue
        analyzed_datasets.add(ds_id)
        if ds_id not in latest:
            latest[ds_id] = {
                "analysis_id": r[0],
                "dataset_id": ds_id,
                "active_revision_id": r[2],
                "hazard_version": r[3],
                "execution_state": r[4],
                "created_utc": r[6],
                "updated_utc": r[7],
            }
    return latest, analyzed_datasets


@router.get("/regions")
def list_reference_regions(
    actor: dict = Depends(require_read_access),
) -> dict[str, Any]:
    _ = actor
    idx = _PIPELINE.ensure_loaded(fetch_remote_trek=False)
    regions = [
        {
            "region_id": r["region_id"],
            "name": r["name"],
            "bounds_lonlat_deg": r["bounds_lonlat_deg"],
            "resolution_m_per_px": r["resolution_m_per_px"],
            "width_px": r["width_px"],
            "height_px": r["height_px"],
            "source": r["source"],
            "preview_url": f"/v1/localization/regions/{r['region_id']}/preview",
        }
        for r in idx.regions
    ]
    return {
        "total_regions": len(regions),
        "total_indexed_tiles": len(idx.tiles),
        "faiss_ntotal": int(idx.faiss_index.ntotal) if idx.faiss_index is not None else 0,
        "regions": regions,
    }


@router.get("/regions/{region_id}/preview")
def get_reference_region_preview(
    region_id: str,
    actor: dict = Depends(require_read_access),
) -> Response:
    _ = actor
    validate_safe_identifier(region_id, label="region_id")
    idx = _PIPELINE.ensure_loaded(fetch_remote_trek=False)
    region = next((r for r in idx.regions if r["region_id"] == region_id), None)
    if region is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown region_id: {region_id}")
    img_path = idx.index_dir / region["preview_rel_path"]
    if not img_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Region preview missing.")
    return Response(content=img_path.read_bytes(), media_type="image/png")


@router.get("/registrations")
def list_discovery_registrations(
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> list[dict[str, Any]]:
    _ = actor
    return list(_load_registrations(container).values())


@router.get("/atlas")
def get_discovery_atlas(
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    _ = actor
    datasets = container.dataset_service.list_datasets()
    regs_by_ds = _load_registrations(container)
    dbp = _db_path(container)

    with sqlite3.connect(str(dbp)) as conn:
        latest_analyses, analyzed_ds_ids = _latest_non_demo_analyses_by_dataset(conn)

        registered_regions: list[dict[str, Any]] = []
        unregistered_images: list[dict[str, Any]] = []
        footprints: list[list[list[float]]] = []
        total_boulders = 0

        for ds in datasets:
            ds_id = ds["dataset_id"]
            if ds_id == "apollo17":
                continue

            analysis = latest_analyses.get(ds_id)
            reg = regs_by_ds.get(ds_id)

            # Check if georeferenced dataset already has bounds from its analysis orthomosaic layer
            if reg is None and ds.get("coordinate_system_mode") == "lunar_georeferenced" and analysis:
                try:
                    layers_resp = container.analysis_service.get_layers(analysis["analysis_id"])
                    ortho = next((l for l in layers_resp.get("layers", []) if l.get("layer_id") == "orthomosaic"), None)
                    b = ortho.get("bounds_lonlat_deg") if ortho else None
                    if isinstance(b, list) and len(b) == 4:
                        w, s, e, n = [float(x) for x in b]
                        reg = {
                            "dataset_id": ds_id,
                            "dataset_name": ds["name"],
                            "analysis_id": analysis["analysis_id"],
                            "revision_id": analysis["active_revision_id"],
                            "method": "geotiff_orthomosaic",
                            "status": "REGISTERED",
                            "confidence": 1.0,
                            "crs_id": ds.get("crs_id") or "IAU_2015:30100",
                            "width_px": ds.get("width_px"),
                            "height_px": ds.get("height_px"),
                            "estimated_orientation_deg": 0.0,
                            "estimated_gsd_m_per_px": ds.get("gsd_m_per_px"),
                            "bounds_lonlat_deg": [w, s, e, n],
                            "footprint_polygon": [[w, s], [e, s], [e, n], [w, n], [w, s]],
                            "center_lon_deg": round((w + e) / 2.0, 7),
                            "center_lat_deg": round((s + n) / 2.0, 7),
                            "preview_url": f"/v1/analyses/{analysis['analysis_id']}/layers/orthomosaic/preview",
                            "registered_utc": analysis["updated_utc"],
                        }
                except Exception:
                    pass

            if reg is not None and reg.get("status") == "REGISTERED":
                boulder_count = 0
                revisions: list[dict[str, Any]] = []
                landing_count = 0
                rover_count = 0
                if analysis:
                    aid = analysis["analysis_id"]
                    rev_id = analysis["active_revision_id"]
                    row_cnt = conn.execute(
                        "SELECT COUNT(*) FROM boulders WHERE analysis_id = ? AND revision_id = ?",
                        (aid, rev_id),
                    ).fetchone()
                    boulder_count = int(row_cnt[0]) if row_cnt else 0
                    total_boulders += boulder_count

                    rev_rows = conn.execute(
                        "SELECT revision_id, revision_number, created_utc FROM revisions WHERE analysis_id = ? ORDER BY revision_number DESC",
                        (aid,),
                    ).fetchall()
                    revisions = [
                        {"revision_id": rr[0], "revision_number": rr[1], "created_utc": rr[2]}
                        for rr in rev_rows
                    ]

                    m_rows = conn.execute(
                        "SELECT mission_kind, COUNT(*) FROM mission_results WHERE analysis_id = ? GROUP BY mission_kind",
                        (aid,),
                    ).fetchall()
                    for mk, mc in m_rows:
                        if "landing" in str(mk):
                            landing_count += int(mc)
                        elif "rover" in str(mk):
                            rover_count += int(mc)

                fp = reg.get("footprint_polygon")
                if not fp and reg.get("bounds_lonlat_deg"):
                    w, s, e, n = reg["bounds_lonlat_deg"]
                    fp = [[w, s], [e, s], [e, n], [w, n], [w, s]]
                if fp:
                    footprints.append(fp)

                terrain_source = "measured_dem" if ds.get("has_dem") else ("ai_estimated" if analysis else "none")
                registered_regions.append(
                    {
                        **reg,
                        "analysis_id": analysis["analysis_id"] if analysis else reg.get("analysis_id"),
                        "revision_id": analysis["active_revision_id"] if analysis else reg.get("revision_id"),
                        "hazard_version": analysis["hazard_version"] if analysis else None,
                        "execution_state": analysis["execution_state"] if analysis else None,
                        "boulder_count": boulder_count,
                        "has_measured_dem": bool(ds.get("has_dem")),
                        "terrain_source": terrain_source,
                        "landing_candidates_count": landing_count,
                        "rover_routes_count": rover_count,
                        "revisions": revisions,
                    }
                )
            else:
                if analysis is None:
                    # Only count analyzed images in unlocated_analyzed so registered + unlocated == total_analyzed
                    continue
                rejected_reason = (
                    reg.get("rejection_reason")
                    if reg and reg.get("status") == "REJECTED"
                    else None
                )
                unregistered_images.append(
                    {
                        "dataset_id": ds_id,
                        "name": ds["name"],
                        "tier": ds.get("tier"),
                        "coordinate_system_mode": ds.get("coordinate_system_mode"),
                        "width_px": ds.get("width_px"),
                        "height_px": ds.get("height_px"),
                        "analysis_id": analysis["analysis_id"],
                        "created_utc": ds.get("created_utc"),
                        "localization_status": "rejected" if rejected_reason else "awaiting_localization",
                        "inlier_count": reg.get("inlier_count") if reg else None,
                        "candidates_evaluated": reg.get("candidates_evaluated") if reg else None,
                        "reason": rejected_reason
                        or "Outside indexed lunar reference coverage and no verifiable LROC ID.",
                    }
                )

    unique_area_m2 = compute_unique_mapped_area_m2(footprints)
    unique_area_km2 = unique_area_m2 / 1_000_000.0
    discovered_pct = (unique_area_m2 / LUNAR_SURFACE_AREA_M2) * 100.0

    return {
        "total_analyzed_images": len(analyzed_ds_ids),
        "registered_regions_count": len(registered_regions),
        "unregistered_images_count": len(unregistered_images),
        "total_unique_mapped_area_m2": round(unique_area_m2, 2),
        "total_unique_mapped_area_km2": round(unique_area_km2, 6),
        "lunar_surface_discovered_pct": round(discovered_pct, 8),
        "total_detected_boulders": total_boulders,
        "registered_regions": registered_regions,
        "unregistered_images": unregistered_images,
    }


@router.get("/datasets/{dataset_id}/intelligence")
def get_registered_dataset_intelligence(
    dataset_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    validate_safe_identifier(dataset_id, label="dataset_id")
    authorize_dataset_access(dataset_id, actor, container, minimum_role="VIEWER")
    ds = container.dataset_service.get_dataset(dataset_id)
    regs = _load_registrations(container)
    reg = regs.get(dataset_id)

    dbp = _db_path(container)
    with sqlite3.connect(str(dbp)) as conn:
        latest_analyses, _ = _latest_non_demo_analyses_by_dataset(conn)
        analysis = latest_analyses.get(dataset_id)

        if reg is None and ds.get("coordinate_system_mode") == "lunar_georeferenced" and analysis:
            layers_resp = container.analysis_service.get_layers(analysis["analysis_id"])
            ortho = next((l for l in layers_resp.get("layers", []) if l.get("layer_id") == "orthomosaic"), None)
            if ortho and ortho.get("bounds_lonlat_deg"):
                reg = {
                    "dataset_id": dataset_id,
                    "bounds_lonlat_deg": ortho["bounds_lonlat_deg"],
                    "width_px": ds.get("width_px"),
                    "height_px": ds.get("height_px"),
                    "estimated_orientation_deg": 0.0,
                    "confidence": 1.0,
                    "method": "geotiff_orthomosaic",
                }

        if reg is None or not reg.get("bounds_lonlat_deg"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Dataset is not spatially registered.",
            )

        bounds = [float(x) for x in reg["bounds_lonlat_deg"]]
        qw = int(reg.get("width_px") or ds.get("width_px") or 512)
        qh = int(reg.get("height_px") or ds.get("height_px") or 512)
        # SingleTileImageryProvider renders the image axis-aligned onto bounds_lonlat_deg [w, s, e, n],
        # so boulder centroids and polygons must use the identical unrotated mapping (orientation=0.0).
        orient = 0.0

        boulders: list[dict[str, Any]] = []
        overlays: list[dict[str, Any]] = []
        mission_summary: dict[str, Any] = {"landing_candidates": [], "rover_routes": []}

        if analysis:
            aid = analysis["analysis_id"]
            rev_id = analysis["active_revision_id"]
            b_rows = conn.execute(
                """
                SELECT boulder_id, pixel_centroid_x, pixel_centroid_y, lunar_lon_deg, lunar_lat_deg,
                       equivalent_diameter_m, confidence_calibrated, confidence_raw, dem_slope_deg, polygon_px_json
                FROM boulders
                WHERE analysis_id = ? AND revision_id = ?
                LIMIT 500
                """,
                (aid, rev_id),
            ).fetchall()

            for br in b_rows:
                lon_deg = br[3]
                lat_deg = br[4]
                if lon_deg is None or lat_deg is None:
                    if br[1] is not None and br[2] is not None:
                        lon_deg, lat_deg = pixel_to_lonlat(float(br[1]), float(br[2]), qw, qh, bounds, orient)
                    else:
                        continue
                poly_lonlat: list[list[float]] = []
                if br[9]:
                    try:
                        pts_px = json.loads(br[9])
                        if isinstance(pts_px, list):
                            step = max(1, len(pts_px) // 16)
                            for pt in pts_px[::step]:
                                if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                                    plon, plat = pixel_to_lonlat(float(pt[0]), float(pt[1]), qw, qh, bounds, orient)
                                    poly_lonlat.append([plon, plat])
                    except Exception:
                        pass

                conf = float(br[6] if br[6] is not None else (br[7] or 0.0))
                boulders.append(
                    {
                        "boulder_id": br[0],
                        "lon_deg": float(lon_deg),
                        "lat_deg": float(lat_deg),
                        "diameter_m": float(br[5]) if br[5] is not None else None,
                        "confidence": round(conf, 4),
                        "dem_slope_deg": float(br[8]) if br[8] is not None else None,
                        "polygon_lonlat": poly_lonlat,
                    }
                )

            try:
                layers_resp = container.analysis_service.get_layers(aid)
                for lyr in layers_resp.get("layers", []):
                    lid = lyr.get("layer_id")
                    if lid in ("boulder_density", "composite_hazard", "dem", "slope", "orthomosaic"):
                        is_terrain = lid in ("dem", "slope")
                        terrain_provenance = (
                            "measured_dem"
                            if (is_terrain and ds.get("has_dem"))
                            else ("ai_estimated" if is_terrain else "derived_analysis")
                        )
                        overlays.append(
                            {
                                "layer_id": lid,
                                "title": lyr.get("title"),
                                "availability_status": lyr.get("availability_status"),
                                "preview_url": f"/v1/analyses/{aid}/layers/{lid}/preview",
                                "terrain_provenance": terrain_provenance,
                            }
                        )
            except Exception:
                pass

            m_rows = conn.execute(
                "SELECT mission_kind, status, summary_json FROM mission_results WHERE analysis_id = ?",
                (aid,),
            ).fetchall()
            for mk, ms, sj in m_rows:
                try:
                    s_obj = json.loads(sj) if sj else {}
                except Exception:
                    s_obj = {}
                if "landing" in str(mk):
                    mission_summary["landing_candidates"].append({"status": ms, **s_obj})
                elif "rover" in str(mk):
                    mission_summary["rover_routes"].append({"status": ms, **s_obj})

    return {
        "dataset_id": dataset_id,
        "analysis_id": analysis["analysis_id"] if analysis else None,
        "revision_id": analysis["active_revision_id"] if analysis else None,
        "has_measured_dem": bool(ds.get("has_dem")),
        "terrain_source": "measured_dem" if ds.get("has_dem") else ("ai_estimated" if analysis else "none"),
        "bounds_lonlat_deg": bounds,
        "registration_confidence": reg.get("confidence", 1.0),
        "registration_method": reg.get("method", "unknown"),
        "boulder_count": len(boulders),
        "boulders": boulders,
        "overlays": overlays,
        "mission": mission_summary,
    }


@router.post("/datasets/{dataset_id}/auto")
def auto_localize_dataset(
    dataset_id: str,
    actor: dict = Depends(require_mutation_access),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    validate_safe_identifier(dataset_id, label="dataset_id")
    authorize_dataset_access(dataset_id, actor, container, minimum_role="RESEARCHER")
    ds = container.dataset_service.get_dataset(dataset_id)
    files = container.dataset_service.resolve_internal_files(dataset_id)
    img_path = files.get("imagery")
    if img_path is None or not img_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset imagery not found.")

    with sqlite3.connect(str(_db_path(container))) as conn:
        latest_analyses, _ = _latest_non_demo_analyses_by_dataset(conn)
        analysis = latest_analyses.get(dataset_id)

    res = _PIPELINE.localize_image(img_path)
    payload = {
        "dataset_id": dataset_id,
        "dataset_name": ds["name"],
        "analysis_id": analysis["analysis_id"] if analysis else None,
        "revision_id": analysis["active_revision_id"] if analysis else None,
        "width_px": ds["width_px"],
        "height_px": ds["height_px"],
        "preview_url": f"/v1/datasets/{dataset_id}/preview?max_dim=1024",
        "registered_utc": datetime.now(timezone.utc).isoformat(),
        **res.to_dict(),
    }
    if res.status == "REGISTERED":
        _save_registration(container, dataset_id, payload)
    return payload


def _compute_manual_payload(
    dataset_id: str,
    req: ManualRegistrationRequest,
    container: AppContainer,
) -> dict[str, Any]:
    ds = container.dataset_service.get_dataset(dataset_id)
    idx = _PIPELINE.ensure_loaded(fetch_remote_trek=False)
    region = next((r for r in idx.regions if r["region_id"] == req.region_id), None)
    if region is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown region_id: {req.region_id}")

    with sqlite3.connect(str(_db_path(container))) as conn:
        latest_analyses, _ = _latest_non_demo_analyses_by_dataset(conn)
        analysis = latest_analyses.get(dataset_id)

    try:
        result = compute_manual_registration(
            region=region,
            query_width_px=int(ds["width_px"] or 512),
            query_height_px=int(ds["height_px"] or 512),
            control_points=[cp.model_dump() for cp in req.control_points] if req.control_points else None,
            transform=req.transform.model_dump() if req.transform else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    return {
        "dataset_id": dataset_id,
        "dataset_name": ds["name"],
        "analysis_id": analysis["analysis_id"] if analysis else None,
        "revision_id": analysis["active_revision_id"] if analysis else None,
        "width_px": ds["width_px"],
        "height_px": ds["height_px"],
        "preview_url": f"/v1/datasets/{dataset_id}/preview?max_dim=1024",
        "registered_utc": datetime.now(timezone.utc).isoformat(),
        **result,
    }


@router.post("/datasets/{dataset_id}/manual/preview")
def preview_manual_registration(
    dataset_id: str,
    req: ManualRegistrationRequest,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    validate_safe_identifier(dataset_id, label="dataset_id")
    authorize_dataset_access(dataset_id, actor, container, minimum_role="VIEWER")
    return _compute_manual_payload(dataset_id, req, container)


@router.post("/datasets/{dataset_id}/manual")
def confirm_manual_registration(
    dataset_id: str,
    req: ManualRegistrationRequest,
    actor: dict = Depends(require_mutation_access),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    validate_safe_identifier(dataset_id, label="dataset_id")
    authorize_dataset_access(dataset_id, actor, container, minimum_role="RESEARCHER")
    payload = _compute_manual_payload(dataset_id, req, container)
    _save_registration(container, dataset_id, payload)
    return payload


@router.delete("/registrations/{dataset_id}")
def delete_registration(
    dataset_id: str,
    actor: dict = Depends(require_mutation_access),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    validate_safe_identifier(dataset_id, label="dataset_id")
    authorize_dataset_access(dataset_id, actor, container, minimum_role="RESEARCHER")
    with sqlite3.connect(str(_db_path(container))) as conn:
        removed = delete_discovery_registration_db(conn, dataset_id)
    return {"deleted": removed, "dataset_id": dataset_id}


@router.get("/tiles/wac/{z}/{x}/{y}.png")
def get_wac_mosaic_tile(
    z: int,
    x: int,
    y: int,
    actor: dict = Depends(require_read_access),
) -> Response:
    _ = actor
    data = get_wac_tile_bytes(z, x, y)
    if data is None:
        return Response(
            content=EMPTY_TILE_PNG,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=3600"},
        )
    return Response(
        content=data,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/tiles/discovery/{z}/{x}/{y}.png")
def get_discovery_pyramid_tile(
    z: int,
    x: int,
    y: int,
    current_only: bool = False,
    dataset_id: str | None = None,
    mode: str = "composited",
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> Response:
    _ = actor
    if dataset_id:
        validate_safe_identifier(dataset_id, label="dataset_id")
    safe_mode = "original" if mode == "original" else "composited"
    regs = list(_load_registrations(container).values())
    datasets = container.dataset_service.list_datasets()
    ds_paths: dict[str, Path] = {}
    for ds in datasets:
        did = ds.get("dataset_id")
        uri = ds.get("storage_uri") or ds.get("file_path")
        if did and uri:
            ds_paths[str(did)] = Path(str(uri))
    data = _TILE_ENGINE.render_discovery_tile(
        z,
        x,
        y,
        registrations=regs,
        dataset_paths=ds_paths,
        current_only=current_only,
        current_dataset_id=dataset_id,
        mode=safe_mode,
    )
    return Response(
        content=data,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=3600"},
    )
