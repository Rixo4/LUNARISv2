"""Unified Science Engine coordinator, locking & restart persistence recovery (Tasks 12, 13, 17)."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status

from backend.core.config import BackendSettings
from backend.infrastructure.storage import ArtifactStorageBackend
from backend.repositories.base import (
    AnalysisRepository,
    BoulderSpatialRepository,
    HazardVersionRepository,
    RevisionRepository,
)
from backend.services.artifact_service import ArtifactService
from backend.services.dataset_service import DatasetService
from backend.services.evidence_cache import PersistentEvidenceCache
from backend.services.model_service import ModelRegistryService
from science.geospatial.raster import RasterProduct, load_raster_product
from science.geospatial.registration import register_terrain_layers
from science.hazards.thresholds import HazardThresholdConfig
from science.integration import (
    AnalysisRequest,
    AnalysisSession,
    CancellationToken,
    LunarisScienceEngine,
    dump_strict_json,
)
from science.integration.engine import _load_cached_boulder_analysis
from science.integration.manifest import build_unified_analysis_manifest
from science.schemas.contracts import BoulderCatalogueRecord
from science.uncertainty.compatibility import MissionRequirements
from science.verification import DetectionRevision, VerificationRevisionHistory


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hazard_config_from_api_payload(payload: dict[str, Any] | None) -> HazardThresholdConfig:
    """Convert validated API `HazardConfigurationInput` dict into strict `HazardThresholdConfig`."""
    hdict = dict(payload or {})
    hdict.pop("async_if_rebuild_required", None)
    if "config_version" in hdict:
        cfg_ver = hdict.pop("config_version")
        hdict.setdefault("version", cfg_ver)
    return HazardThresholdConfig(**hdict)


def mission_requirements_from_api_payload(payload: dict[str, Any] | None) -> MissionRequirements:
    """Convert partial or full API `MissionRequirementsInput` payload cleanly with safe defaults."""
    mdict = dict(payload or {})
    mdict.setdefault("mission_id", "custom_mission")
    mdict.setdefault("display_name", "Custom Lunar Mission Requirements (Illustrative)")
    mdict.setdefault("min_hazardous_diameter_m", 2.0)
    mdict.setdefault("max_acceptable_slope_deg", 10.0)
    return MissionRequirements(**mdict)


def _record_from_dict(d: dict[str, Any]) -> BoulderCatalogueRecord:
    return BoulderCatalogueRecord(
        boulder_id=d["boulder_id"],
        source_image=d["source_image"],
        model_id=d["model_id"],
        checkpoint_sha256=d["checkpoint_sha256"],
        profile_id=d["profile_id"],
        confidence_raw=d.get("confidence_raw"),
        confidence_calibrated=d.get("confidence_calibrated"),
        bbox_px=d["bbox_px"],
        polygon_px=d["polygon_px"],
        pixel_centroid=d["pixel_centroid"],
        projected_centroid_m=d.get("projected_centroid_m"),
        lunar_lon_lat_deg=d.get("lunar_lon_lat_deg"),
        crs=d.get("crs"),
        gsd_m_per_px=d.get("gsd_m_per_px"),
        pixel_area=d["pixel_area"],
        area_m2=d.get("area_m2"),
        feret_max_px=d["feret_max_px"],
        feret_max_m=d.get("feret_max_m"),
        feret_min_px=d["feret_min_px"],
        feret_min_m=d.get("feret_min_m"),
        equivalent_diameter_px=d["equivalent_diameter_px"],
        equivalent_diameter_m=d.get("equivalent_diameter_m"),
        major_axis_m=d.get("major_axis_m"),
        minor_axis_m=d.get("minor_axis_m"),
        aspect_ratio=d.get("aspect_ratio"),
        perimeter_m=d.get("perimeter_m"),
        height_m=d.get("height_m"),
        dem_elevation_m=d.get("dem_elevation_m"),
        dem_slope_deg=d.get("dem_slope_deg"),
        coverage_valid=d.get("coverage_valid"),
        uncertainty_flags=list(d.get("uncertainty_flags") or []),
        detectability_note=d.get("detectability_note", ""),
        provenance=dict(d.get("provenance") or {}),
        polygon_projected_m=d.get("polygon_projected_m"),
        polygon_lunar_lon_lat_deg=d.get("polygon_lunar_lon_lat_deg"),
        uncertainty=dict(d.get("uncertainty") or {}),
        raw_detection_snapshot=dict(d.get("raw_detection_snapshot") or {}),
    )


class ScienceCoordinatorService:
    """Thread-safe coordinator binding `LunarisScienceEngine` to SQLite & artifact storage."""

    def __init__(
        self,
        *,
        settings: BackendSettings,
        analysis_repo: AnalysisRepository,
        revision_repo: RevisionRepository,
        hazard_repo: HazardVersionRepository,
        dataset_service: DatasetService,
        model_service: ModelRegistryService,
        artifact_service: ArtifactService,
        storage: ArtifactStorageBackend,
        boulder_spatial_repo: BoulderSpatialRepository | None = None,
        metrics: Any | None = None,
    ) -> None:
        self._settings = settings
        self._analysis_repo = analysis_repo
        self._revision_repo = revision_repo
        self._hazard_repo = hazard_repo
        self._datasets = dataset_service
        self._models = model_service
        self._artifacts = artifact_service
        self._storage = storage
        self._boulder_spatial_repo = boulder_spatial_repo
        self._metrics = metrics

        self._engine = LunarisScienceEngine(repo_root=settings.repo_root)
        self._evidence_cache = PersistentEvidenceCache(storage=storage)
        self._last_evidence_cache_event: dict[str, Any] = {}
        self._locks_guard = threading.Lock()
        self._analysis_locks: dict[str, threading.RLock] = {}

    @property
    def engine(self) -> LunarisScienceEngine:
        return self._engine

    def lock_for(self, analysis_id: str) -> threading.RLock:
        with self._locks_guard:
            if analysis_id not in self._analysis_locks:
                self._analysis_locks[analysis_id] = threading.RLock()
            return self._analysis_locks[analysis_id]

    def resolve_cached_catalogue_for(
        self,
        *,
        dataset_id: str,
        model_id: str,
        inference_profile: str,
        reuse_cached_detections: bool,
    ) -> Path | None:
        if not reuse_cached_detections:
            return None
        if dataset_id == "apollo17" and model_id == "lunaris-v3-exp-c-yolo26s-seg" and inference_profile == "regional_scan":
            cat = self._settings.repo_root / "science" / "reports" / "apollo17_photometry_v1" / "boulder_catalogue_stage03e.json"
            if cat.is_file():
                return cat
        return None

    def build_analysis_request(
        self,
        *,
        analysis_id: str,
        dataset_id: str,
        model_id: str,
        inference_profile: str,
        execution_mode: str,
        reuse_cached_detections: bool,
        confidence_threshold: float | None,
        hazard_config: dict[str, Any],
        mission_requirements: dict[str, Any],
        is_demonstration: bool,
    ) -> AnalysisRequest:
        files = self._datasets.resolve_internal_files(dataset_id)
        if files["imagery"] is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Imagery missing for dataset '{dataset_id}'.")

        ckpt_path = self._models.resolve_server_checkpoint_path(model_id)
        if ckpt_path is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Model '{model_id}' has no trained checkpoint available locally (pending GPU training).",
            )

        cached_cat = self.resolve_cached_catalogue_for(
            dataset_id=dataset_id,
            model_id=model_id,
            inference_profile=inference_profile,
            reuse_cached_detections=reuse_cached_detections,
        )

        hcfg = hazard_config_from_api_payload(hazard_config)
        mreq = mission_requirements_from_api_payload(mission_requirements)
        ds_meta = self._datasets.get_dataset_metadata(dataset_id)
        product_id = (ds_meta.get("metadata") or {}).get("product_id") or ds_meta.get("name")

        return AnalysisRequest(
            source_imagery_path=files["imagery"],
            dem_path=files["dem"],
            coverage_path=files["coverage"],
            assumed_gsd_m_per_px=ds_meta.get("gsd_m_per_px"),
            cached_catalogue_path=cached_cat,
            checkpoint_path=ckpt_path,
            inference_profile=inference_profile,
            confidence_threshold=confidence_threshold,
            mode=execution_mode,  # type: ignore[arg-type]
            hazard_config=hcfg,
            mission_requirements=mreq,
            solar_product_id=product_id,
            population_n_bootstrap=40,
            analysis_id=analysis_id,
            is_demonstration=is_demonstration,
            region_id=dataset_id,
        )

    @staticmethod
    def _sync_session_hazard_version(session: AnalysisSession, hazard_version: int) -> None:
        """Keep `session.manifest['hazards']['hazard_version']` aligned with SQLite hazard_version."""
        hazards = session.manifest.setdefault("hazards", {})
        if isinstance(hazards, dict):
            hazards["hazard_version"] = int(hazard_version)

    def persist_completed_session(
        self,
        session: AnalysisSession,
        *,
        hazard_version: int,
        job_id: str | None = None,
    ) -> None:
        """Persist baseline snapshot, active revision, hazard version & strict manifest atomically."""
        aid = session.analysis_id
        rev = session.revision_history.active_revision
        self._sync_session_hazard_version(session, hazard_version)

        base_key = f"analyses/{aid}/baseline_catalogue.json"
        if not self._storage.exists(base_key):
            base_payload = dump_strict_json({"records": [r.to_dict() for r in session.revision_history.baseline_analysis.records]})
            self._storage.put_bytes(base_key, base_payload.encode("utf-8"))

        # Persist all unpersisted revisions in lineage order
        for r_item in session.revision_history.revisions:
            r_key = f"analyses/{aid}/revisions/{r_item.revision_id}.json"
            if not self._storage.exists(r_key):
                r_bytes = dump_strict_json(
                    {
                        "records": [rec.to_dict() for rec in r_item.active_records],
                        "rejected_boulder_ids": list(r_item.rejected_boulder_ids),
                        "accepted_boulder_ids": list(r_item.accepted_boulder_ids),
                        "uncertain_boulder_ids": list(r_item.uncertain_boulder_ids),
                        "human_added_boulder_ids": list(r_item.human_added_boulder_ids),
                        "edited_boulder_ids": list(r_item.edited_boulder_ids),
                        "unusable_areas_px": list(r_item.unusable_areas_px),
                        "reviewer_notes": list(r_item.reviewer_notes),
                    }
                ).encode("utf-8")
                self._storage.put_bytes(r_key, r_bytes)
            self._revision_repo.save_revision(
                {
                    "analysis_id": aid,
                    "revision_id": r_item.revision_id,
                    "parent_revision_id": r_item.parent_revision_id,
                    "revision_number": r_item.revision_number,
                    "reviewer_id": r_item.reviewer_id,
                    "catalogue_digest": r_item.catalogue_digest,
                    "records_storage_key": r_key,
                    "summary": r_item.to_summary_dict(),
                    "is_demonstration_only": r_item.is_demonstration_only,
                    "created_utc": r_item.created_utc,
                }
            )

        # Save hazard version record if not yet recorded for this (aid, hazard_version)
        existing_vers = {v["hazard_version"] for v in self._hazard_repo.list_versions(aid)}
        if hazard_version not in existing_vers:
            self._hazard_repo.save_version(
                {
                    "analysis_id": aid,
                    "hazard_version": hazard_version,
                    "revision_id": rev.revision_id,
                    "config": session.hazard_result.classification.threshold_config.to_dict(),
                    "hazard_summary": session.manifest["hazards"],
                }
            )

        if self._boulder_spatial_repo is not None:
            existing_spatial = self._boulder_spatial_repo.list_for_revision(aid, rev.revision_id, limit=1)
            if not existing_spatial:
                self._boulder_spatial_repo.upsert_boulders_for_revision(
                    analysis_id=aid,
                    revision_id=rev.revision_id,
                    records=[r.to_dict() for r in rev.active_records],
                )

        dashboard = self._engine.get_evidence_dashboard(aid)
        if self._settings.evidence_cache_enabled:
            self._persist_evidence_snapshots(session)
        self._analysis_repo.update_state(
            aid,
            execution_state=session.execution_status.state,
            active_revision_id=rev.revision_id,
            hazard_version=hazard_version,
            latest_job_id=job_id,
            baseline_snapshot_key=base_key,
            config_json={
                "hazard_configuration": session.request.hazard_config.to_dict(),
                "mission_requirements": session.request.mission_requirements.to_dict(),
                "confidence_threshold": session.request.confidence_threshold,
            },
            manifest_json=session.manifest,
            evidence_json=dashboard,
        )

    def _load_raster_with_cache(
        self,
        dataset_id: str,
        role_key: str,
        path: Path,
        *,
        expected_role: str,
        assumed_gsd_m_per_px: float | None = None,
    ) -> RasterProduct:
        if self._settings.evidence_cache_enabled:
            cached, _ = self._evidence_cache.try_load_raster(dataset_id, role_key, path)
            if cached is not None:
                if self._metrics is not None:
                    self._metrics.inc("raster_cache_hits")
                return cached
        if self._metrics is not None:
            self._metrics.inc("raster_cache_misses")
        rp = load_raster_product(
            path,
            expected_role=expected_role,
            assumed_gsd_m_per_px=assumed_gsd_m_per_px,
        )
        if self._settings.evidence_cache_enabled:
            self._evidence_cache.save_raster(dataset_id, role_key, rp)
        return rp

    def _persist_evidence_snapshots(self, session: AnalysisSession) -> None:
        import hashlib

        aid = session.analysis_id
        ds_id = session.request.region_id or aid
        rev = session.revision_history.active_revision
        try:
            if not self._storage.exists(f"cache/rasters/{ds_id}/imagery.json"):
                self._evidence_cache.save_raster(ds_id, "imagery", session.source_raster)
            if session.dem is not None and not self._storage.exists(f"cache/rasters/{ds_id}/dem.json"):
                self._evidence_cache.save_raster(ds_id, "dem", session.dem)
            if session.coverage is not None and not self._storage.exists(f"cache/rasters/{ds_id}/coverage.json"):
                self._evidence_cache.save_raster(ds_id, "coverage", session.coverage)
            if session.registration is not None and not self._storage.exists(f"analyses/{aid}/registration_cache.json"):
                self._evidence_cache.save_registration(
                    aid,
                    src_sha256=session.source_raster.sha256,
                    dem_sha256=session.dem.sha256 if session.dem else None,
                    cov_sha256=session.coverage.sha256 if session.coverage else None,
                    reg=session.registration,
                )
            ev_prefix = f"analyses/{aid}/revisions/{rev.revision_id}/evidence_cache"
            ev = session.hazard_result.evidence
            already_cached = False
            if self._storage.exists(f"{ev_prefix}.json"):
                try:
                    prev_m = json.loads(self._storage.read_bytes(f"{ev_prefix}.json").decode("utf-8"))
                    already_cached = (
                        prev_m.get("catalogue_digest") == rev.catalogue_digest
                        and prev_m.get("evidence_cache_key") == ev.cache_key
                    )
                except Exception:
                    already_cached = False
            if already_cached:
                return
            cfg = session.hazard_result.classification.threshold_config
            grid_key = f"{session.source_raster.sha256}_{cfg.cell_size_m}_{session.coverage.sha256 if session.coverage else 'none'}"
            vis_key: str | None = None
            vis_obj = None
            if session.uncertainty_result is not None:
                vcfg = session.request.visibility_config
                vis_key = hashlib.sha256(
                    json.dumps(
                        {
                            "src": session.source_raster.sha256,
                            "cov": session.coverage.sha256 if session.coverage else None,
                            "grid": f"{ev.grid.width}x{ev.grid.height}@{ev.grid.cell_size_x_m}",
                            "vis": vcfg.version,
                            "win": vcfg.local_contrast_window_px,
                            "dq": vcfg.dark_quantile,
                            "solar": vcfg.has_validated_solar_geometry,
                        },
                        sort_keys=True,
                    ).encode("utf-8")
                ).hexdigest()[:20]
                vis_obj = session.uncertainty_result.visibility
            self._evidence_cache.save_evidence_layers(
                analysis_id=aid,
                revision_id=rev.revision_id,
                catalogue_digest=rev.catalogue_digest,
                grid_key=grid_key,
                evidence=ev,
                visibility_key=vis_key,
                visibility=vis_obj,
            )
        except Exception:
            pass

    def ensure_session_loaded(self, analysis_id: str) -> AnalysisSession:
        """Return live `AnalysisSession` or seamlessly reconstruct it from SQLite + verified evidence cache."""
        try:
            session = self._engine.get_analysis(analysis_id)
            row = self._analysis_repo.get(analysis_id)
            if row is not None:
                self._sync_session_hazard_version(session, int(row.get("hazard_version") or 1))
            return session
        except KeyError:
            pass

        with self.lock_for(analysis_id):
            try:
                session = self._engine.get_analysis(analysis_id)
                row = self._analysis_repo.get(analysis_id)
                if row is not None:
                    self._sync_session_hazard_version(session, int(row.get("hazard_version") or 1))
                return session
            except KeyError:
                pass

            row = self._analysis_repo.get(analysis_id)
            if row is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown analysis_id: {analysis_id}")
            if not row.get("baseline_snapshot_key"):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Analysis '{analysis_id}' is in state '{row['execution_state']}' and has no completed baseline snapshot yet.",
                )

            dataset_id = row["dataset_id"]
            files = self._datasets.resolve_internal_files(dataset_id)
            ds_meta = self._datasets.get_dataset_metadata(dataset_id)
            src_raster = self._load_raster_with_cache(
                dataset_id,
                "imagery",
                files["imagery"],
                expected_role="orthomosaic_imagery",
                assumed_gsd_m_per_px=ds_meta.get("gsd_m_per_px"),
            )
            dem_raster = (
                self._load_raster_with_cache(dataset_id, "dem", files["dem"], expected_role="dem_elevation_m")
                if files["dem"]
                else None
            )
            cov_raster = (
                self._load_raster_with_cache(
                    dataset_id, "coverage", files["coverage"], expected_role="discrete_coverage_mask"
                )
                if files["coverage"]
                else None
            )

            reg = None
            if dem_raster is not None and src_raster.georeferenced:
                if self._settings.evidence_cache_enabled:
                    reg, _ = self._evidence_cache.try_load_registration(
                        analysis_id,
                        src_sha256=src_raster.sha256,
                        dem_sha256=dem_raster.sha256,
                        cov_sha256=cov_raster.sha256 if cov_raster else None,
                    )
                if reg is None:
                    reg = register_terrain_layers(
                        src_raster,
                        dem=dem_raster,
                        coverage=cov_raster,
                        repo_root=str(self._settings.repo_root),
                    )
                    if self._settings.evidence_cache_enabled:
                        self._evidence_cache.save_registration(
                            analysis_id,
                            src_sha256=src_raster.sha256,
                            dem_sha256=dem_raster.sha256,
                            cov_sha256=cov_raster.sha256 if cov_raster else None,
                            reg=reg,
                        )

            base_path = self._storage.resolve_local_path(row["baseline_snapshot_key"])
            baseline_analysis = _load_cached_boulder_analysis(
                catalogue_path=base_path,
                source_raster=src_raster,
                dem=dem_raster,
                coverage=cov_raster,
                registration=reg,
            )

            revs = self._revision_repo.list_for_analysis(analysis_id)
            if self._settings.evidence_cache_enabled and revs:
                # Prime in-memory Stage 03C/03D evidence caches from verified NPZ snapshots
                primed_any = False
                for rrow in revs:
                    ev_bundle, rej_reason = self._evidence_cache.try_load_evidence_layers(
                        analysis_id=analysis_id,
                        revision_id=rrow["revision_id"],
                        expected_catalogue_digest=rrow["catalogue_digest"],
                    )
                    if ev_bundle is not None:
                        primed_any = True
                        ev_obj = ev_bundle["evidence"]
                        gkey = ev_bundle["grid_key"]
                        ekey = ev_bundle["evidence_cache_key"]
                        self._engine._hazard_pipeline._grid_cache[gkey] = ev_obj.grid
                        self._engine._hazard_pipeline._evidence_cache[ekey] = ev_obj
                        self._engine._uncertainty_pipeline._hazard_pipeline._grid_cache[gkey] = ev_obj.grid
                        self._engine._uncertainty_pipeline._hazard_pipeline._evidence_cache[ekey] = ev_obj
                        if ev_bundle.get("visibility_key") and ev_bundle.get("visibility") is not None:
                            self._engine._uncertainty_pipeline._visibility_cache[ev_bundle["visibility_key"]] = ev_bundle[
                                "visibility"
                            ]
                        self._last_evidence_cache_event = {"analysis_id": analysis_id, "hit": True, "revision_id": rrow["revision_id"]}
                    elif rej_reason and rej_reason != "evidence_cache_missing":
                        self._last_evidence_cache_event = {
                            "analysis_id": analysis_id,
                            "hit": False,
                            "revision_id": rrow["revision_id"],
                            "reason": rej_reason,
                        }
                if self._metrics is not None:
                    self._metrics.inc("evidence_cache_hits" if primed_any else "evidence_cache_misses")

            cfg = row["config"]
            resolved_ckpt = self._models.resolve_server_checkpoint_path(row["model_id"])
            # Preserve historical completed baselines even if the model_id weight file was later replaced
            ckpt_path = None
            if resolved_ckpt is not None and resolved_ckpt.is_file():
                import hashlib

                h = hashlib.sha256()
                with resolved_ckpt.open("rb") as f:
                    for chunk in iter(lambda: f.read(65536), b""):
                        h.update(chunk)
                if h.hexdigest().lower() == baseline_analysis.stage02.checkpoint_sha256.lower():
                    ckpt_path = resolved_ckpt
            req = AnalysisRequest(
                source_imagery_path=files["imagery"],
                dem_path=files["dem"],
                coverage_path=files["coverage"],
                assumed_gsd_m_per_px=ds_meta.get("gsd_m_per_px"),
                cached_catalogue_path=base_path,
                checkpoint_path=ckpt_path,
                inference_profile=row["inference_profile"],
                confidence_threshold=cfg.get("confidence_threshold"),
                mode=row["execution_mode"],
                hazard_config=HazardThresholdConfig(**(cfg.get("hazard_configuration") or {})),
                mission_requirements=mission_requirements_from_api_payload(cfg.get("mission_requirements")),
                solar_product_id=(ds_meta.get("metadata") or {}).get("product_id") or ds_meta.get("name"),
                population_n_bootstrap=40,
                analysis_id=analysis_id,
                is_demonstration=row["is_demonstration"],
                region_id=dataset_id,
            )

            # Rehydrate baseline cleanly using cached rasters + registration + evidence layers (zero AI, zero geo subprocess!)
            session = self._engine.analyze_region(
                req,
                cached_analysis=baseline_analysis,
                cached_registration=reg,
                cached_rasters=(src_raster, dem_raster, cov_raster),
            )

            # Replay persisted revision lineage if active revision > rev_0000
            if len(revs) > 1:
                for rrow in revs[1:]:
                    rsum = rrow["summary"]
                    raw_rev_payload = json.loads(self._storage.read_bytes(rrow["records_storage_key"]).decode("utf-8"))
                    rec_dicts = raw_rev_payload["records"]
                    active_recs = tuple(_record_from_dict(rd) for rd in rec_dicts)
                    rebuilt_rev = DetectionRevision(
                        revision_id=rrow["revision_id"],
                        parent_revision_id=rrow["parent_revision_id"],
                        revision_number=int(rrow["revision_number"]),
                        created_utc=rrow["created_utc"],
                        reviewer_id=rrow["reviewer_id"],
                        summary_reason=rsum.get("summary_reason", ""),
                        actions=(),
                        active_records=active_recs,
                        rejected_boulder_ids=tuple(raw_rev_payload.get("rejected_boulder_ids") or ()),
                        accepted_boulder_ids=tuple(raw_rev_payload.get("accepted_boulder_ids") or ()),
                        uncertain_boulder_ids=tuple(raw_rev_payload.get("uncertain_boulder_ids") or ()),
                        human_added_boulder_ids=tuple(raw_rev_payload.get("human_added_boulder_ids") or ()),
                        edited_boulder_ids=tuple(raw_rev_payload.get("edited_boulder_ids") or ()),
                        unusable_areas_px=tuple(raw_rev_payload.get("unusable_areas_px") or ()),
                        reviewer_notes=tuple(raw_rev_payload.get("reviewer_notes") or ()),
                        stale_modules=tuple(rsum.get("stale_modules") or ()),
                        catalogue_digest=rrow["catalogue_digest"],
                        baseline_ai_digest=session.revision_history.baseline_digest,
                        is_demonstration_only=bool(rrow["is_demonstration_only"]),
                        human_verified_not_ground_truth=True,
                    )
                    session.revision_history.append_revision(rebuilt_rev)
                # Recompute downstream hazard/uncertainty for latest active revision
                session = self._engine._recalculate_after_revision(
                    session,
                    session.revision_history.active_revision,
                    t0=0.0,
                )

            if self._settings.evidence_cache_enabled:
                self._persist_evidence_snapshots(session)

            self._sync_session_hazard_version(session, int(row.get("hazard_version") or 1))
            return session

    def enrich_analysis_heights(self, analysis_id: str) -> dict[str, Any]:
        """Compute & persist shadow-photometry boulder heights for an existing analysis without rerunning AI."""
        from dataclasses import replace as dc_replace
        from science.photometry.pipeline import merge_photometry_into_records

        session = self.ensure_session_loaded(analysis_id)
        row = self._analysis_repo.get(analysis_id) or {}
        ds_meta = self._datasets.get_dataset_metadata(row["dataset_id"]) if row.get("dataset_id") else {}
        prod_hint = (ds_meta.get("metadata") or {}).get("product_id") or ds_meta.get("name")
        req_eff = dc_replace(session.request, solar_product_id=prod_hint or session.request.solar_product_id)

        rev = session.revision_history.active_revision
        working = dc_replace(session.revision_history.baseline_analysis, records=rev.active_records)
        prov = self._engine._resolve_illumination_provenance(working, req_eff)
        phot_res = self._engine._photometry_pipeline.run(
            working,
            provenance=prov,
            dem=session.dem,
            registration=session.registration,
            visibility_result=session.uncertainty_result.visibility if session.uncertainty_result else None,
            visibility_config=req_eff.visibility_config,
            mission=req_eff.mission_requirements,
            grid=session.hazard_result.evidence.grid,
        )
        enriched_recs = merge_photometry_into_records(rev.active_records, phot_res)
        if hasattr(session.revision_history, "_revisions") and session.revision_history._revisions:
            session.revision_history._revisions[-1] = dc_replace(rev, active_records=enriched_recs)
        session.revision_history._baseline_analysis = dc_replace(
            session.revision_history.baseline_analysis,
            records=enriched_recs,
        )

        phot_sum = {
            "executed": True,
            "product_id": prov.product_id,
            "solar_geometry_available": prov.solar_geometry.available,
            "solar_geometry_status": prov.solar_geometry.status,
            "solar_incidence_deg": prov.solar_geometry.solar_incidence_deg,
            "solar_elevation_deg": prov.solar_geometry.solar_elevation_deg,
            "solar_azimuth_deg": prov.solar_geometry.solar_azimuth_deg,
            "candidate_shadow_count": phot_res.illumination_observation["shadow_candidate_count"],
            "conditional_heights_computed": (
                phot_res.illumination_observation["height_status_counts"]["FLAT_TERRAIN_CONDITIONAL"]
                + phot_res.illumination_observation["height_status_counts"]["TERRAIN_CORRECTED_CONDITIONAL"]
            ),
            "heights_preserved_null": phot_res.illumination_observation["height_status_counts"]["UNAVAILABLE"],
            "height_screening_summary": phot_res.height_screening_summary,
            "runtime_ms": phot_res.runtime_ms,
        }
        session.photometry_summary = phot_sum
        if isinstance(session.manifest, dict):
            adv = session.manifest.setdefault("advanced_scientific_evidence", {})
            if isinstance(adv, dict):
                adv["photometry"] = phot_sum
                adv["photometry_status"] = prov.solar_geometry.status
                adv["valid_conditional_height_count"] = phot_sum["conditional_heights_computed"]

        # Persist updated revision JSON & SQLite boulder records
        r_key = f"analyses/{analysis_id}/revisions/{rev.revision_id}.json"
        r_bytes = dump_strict_json(
            {
                "records": [rec.to_dict() for rec in enriched_recs],
                "rejected_boulder_ids": list(rev.rejected_boulder_ids),
                "accepted_boulder_ids": list(rev.accepted_boulder_ids),
                "uncertain_boulder_ids": list(rev.uncertain_boulder_ids),
                "human_added_boulder_ids": list(rev.human_added_boulder_ids),
                "edited_boulder_ids": list(rev.edited_boulder_ids),
                "unusable_areas_px": list(rev.unusable_areas_px),
                "reviewer_notes": list(rev.reviewer_notes),
            }
        ).encode("utf-8")
        self._storage.put_bytes(r_key, r_bytes)
        if self._boulder_spatial_repo is not None:
            self._boulder_spatial_repo.upsert_boulders_for_revision(
                analysis_id=analysis_id,
                revision_id=rev.revision_id,
                records=[r.to_dict() for r in enriched_recs],
            )

        dashboard = self._engine.get_evidence_dashboard(analysis_id)
        self._analysis_repo.update_state(
            analysis_id,
            execution_state=row.get("execution_state") or session.execution_status.state,
            manifest_json=session.manifest,
            evidence_json=dashboard,
        )
        return phot_sum
