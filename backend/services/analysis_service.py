"""Unified Analysis, Boulders, Hazards, Missions & Review application service (Tasks 07-11, 17)."""
from __future__ import annotations

import math
import time
import uuid
from typing import Any

from fastapi import HTTPException, status

from backend.core.config import BackendSettings
from backend.repositories.base import AnalysisRepository, HazardVersionRepository, RevisionRepository
from backend.services.artifact_service import ArtifactService
from backend.services.dataset_service import DatasetService
from backend.services.job_service import JobService
from backend.services.model_service import ModelRegistryService
from backend.services.science_service import ScienceCoordinatorService, hazard_config_from_api_payload
from science.hazards.thresholds import HazardThresholdConfig
from science.population.size_frequency import summarize_array_stats
from science.schemas.contracts import make_lunar_feature_collection
from science.uncertainty.compatibility import MissionRequirements


def _coerce_float_filter(val: Any) -> float | None:
    return float(val) if val is not None and math.isfinite(float(val)) else None


class AnalysisService:
    """High-level application service decoupling HTTP transport from scientific computation."""

    def __init__(
        self,
        *,
        settings: BackendSettings,
        analysis_repo: AnalysisRepository,
        revision_repo: RevisionRepository,
        hazard_repo: HazardVersionRepository,
        dataset_service: DatasetService,
        model_service: ModelRegistryService,
        science_service: ScienceCoordinatorService,
        job_service: JobService,
        artifact_service: ArtifactService,
    ) -> None:
        self._settings = settings
        self._analyses = analysis_repo
        self._revisions = revision_repo
        self._hazards = hazard_repo
        self._datasets = dataset_service
        self._models = model_service
        self._science = science_service
        self._jobs = job_service
        self._artifacts = artifact_service

    def submit_analysis(
        self,
        payload: dict[str, Any],
        *,
        project_id: str = "proj_local_demo",
        owner_user_id: str = "local_demo",
    ) -> tuple[dict[str, Any], bool]:
        """Validate dataset/model upfront, enforce idempotency, and enqueue background job."""
        idem_key = payload.get("idempotency_key")
        if idem_key:
            existing = self._analyses.get_by_idempotency_key(idem_key)
            if existing is not None:
                # Scope idempotency key to matching owner/project in multi-tenant mode
                if existing.get("owner_user_id") != owner_user_id and existing.get("project_id") != project_id:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Idempotency key belongs to another project.",
                    )
                job_id = existing.get("latest_job_id") or ""
                return (
                    {
                        "analysis_id": existing["analysis_id"],
                        "job_id": job_id,
                        "status": existing["execution_state"],
                        "execution_mode": existing["execution_mode"],
                        "reuse_cached_detections": bool(payload.get("reuse_cached_detections", True)),
                        "deduplicated": True,
                        "status_url": f"/v1/analyses/{existing['analysis_id']}/status",
                        "job_url": f"/v1/jobs/{job_id}",
                    },
                    True,
                )

        # Upfront validation (fails fast before queueing if dataset missing or model untrained)
        self._datasets.resolve_internal_files(payload["dataset_id"])
        ckpt = self._models.resolve_server_checkpoint_path(payload["model_id"])
        if ckpt is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Model '{payload['model_id']}' checkpoint is unavailable (pending GPU training).",
            )

        analysis_id = f"an_{uuid.uuid4().hex[:12]}"
        self._analyses.create(
            {
                "analysis_id": analysis_id,
                "project_id": project_id,
                "owner_user_id": owner_user_id,
                "dataset_id": payload["dataset_id"],
                "model_id": payload["model_id"],
                "inference_profile": payload["inference_profile"],
                "execution_mode": payload["execution_mode"],
                "execution_state": "PENDING",
                "idempotency_key": idem_key,
                "config": {
                    "hazard_configuration": payload.get("hazard_configuration") or {},
                    "mission_requirements": payload.get("mission_requirements") or {},
                    "confidence_threshold": payload.get("confidence_threshold"),
                },
                "is_demonstration": bool(payload.get("is_demonstration", False)),
            }
        )
        job, _ = self._jobs.enqueue_job(
            analysis_id=analysis_id,
            job_type="ANALYZE_REGION",
            payload=payload,
        )
        self._analyses.update_state(analysis_id, execution_state="PENDING", latest_job_id=job["job_id"])
        return (
            {
                "analysis_id": analysis_id,
                "job_id": job["job_id"],
                "status": "PENDING",
                "execution_mode": payload["execution_mode"],
                "reuse_cached_detections": bool(payload.get("reuse_cached_detections", True)),
                "deduplicated": False,
                "status_url": f"/v1/analyses/{analysis_id}/status",
                "job_url": f"/v1/jobs/{job['job_id']}",
            },
            False,
        )

    def list_analyses(self, *, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        return [self._summary_row(r) for r in self._analyses.list_all(limit=limit, offset=offset)]

    def get_analysis_detail(self, analysis_id: str) -> dict[str, Any]:
        row = self._require_row(analysis_id)
        return {**self._summary_row(row), "manifest": row.get("manifest")}

    def get_analysis_status(self, analysis_id: str) -> dict[str, Any]:
        row = self._require_row(analysis_id)
        job = self._jobs.get_job(row["latest_job_id"]) if row.get("latest_job_id") else None
        return {
            "analysis_id": analysis_id,
            "execution_state": row["execution_state"],
            "active_revision_id": row["active_revision_id"],
            "hazard_version": int(row["hazard_version"]),
            "latest_job_id": row.get("latest_job_id"),
            "job_status": job["status"] if job else None,
            "job_phase": job["phase"] if job else None,
            "progress_fraction": job["progress_fraction"] if job else None,
            "error": job.get("error") if job else None,
        }

    def get_capabilities(self, analysis_id: str) -> dict[str, Any]:
        row = self._require_row(analysis_id)
        if row.get("manifest"):
            return row["manifest"]["capabilities"]
        session = self._science.ensure_session_loaded(analysis_id)
        return session.manifest["capabilities"]

    def cancel_analysis(self, analysis_id: str) -> dict[str, Any]:
        row = self._require_row(analysis_id)
        if not row.get("latest_job_id"):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Analysis has no active background job to cancel.")
        return self._jobs.cancel_job(row["latest_job_id"])

    def query_boulders(
        self,
        analysis_id: str,
        *,
        limit: int = 50,
        offset: int = 0,
        sort_by: str = "boulder_id",
        sort_dir: str = "asc",
        min_confidence: float | None = None,
        min_diameter_m: float | None = None,
        max_diameter_m: float | None = None,
        diameter_metric: str = "equivalent_diameter_m",
        quality_flag: str | None = None,
        review_status: str | None = None,
        bbox_px: tuple[float, float, float, float] | None = None,
    ) -> dict[str, Any]:
        session = self._science.ensure_session_loaded(analysis_id)
        rev = session.revision_history.active_revision
        filtered = self._filter_records(
            rev,
            min_confidence=min_confidence,
            min_diameter_m=min_diameter_m,
            max_diameter_m=max_diameter_m,
            diameter_metric=diameter_metric,
            quality_flag=quality_flag,
            review_status=review_status,
            bbox_px=bbox_px,
        )

        reverse = sort_dir.lower() == "desc"
        allowed_sorts = {"boulder_id", "equivalent_diameter_m", "feret_max_m", "confidence_raw", "area_m2", "dem_slope_deg"}
        if sort_by not in allowed_sorts:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported sort_by='{sort_by}'.")

        def _sort_key(r: Any) -> Any:
            val = getattr(r, sort_by, None)
            if val is None:
                return (1, 0.0) if not reverse else (0, -1e18)
            return (0, val)

        ordered = sorted(filtered, key=_sort_key, reverse=reverse)
        page = ordered[offset : offset + limit]
        return {
            "analysis_id": analysis_id,
            "revision_id": rev.revision_id,
            "total_filtered": len(ordered),
            "limit": limit,
            "offset": offset,
            "records": [r.to_dict() for r in page],
        }

    def get_boulder_detail(self, analysis_id: str, boulder_id: str) -> dict[str, Any]:
        session = self._science.ensure_session_loaded(analysis_id)
        try:
            return self._science.engine.inspect_boulder(analysis_id, boulder_id)
        except KeyError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    def get_boulder_statistics(self, analysis_id: str) -> dict[str, Any]:
        import numpy as np

        session = self._science.ensure_session_loaded(analysis_id)
        rev = session.revision_history.active_revision
        recs = rev.active_records
        eq = np.array([r.equivalent_diameter_m for r in recs if r.equivalent_diameter_m is not None], dtype=float)
        fer = np.array([r.feret_max_m for r in recs if r.feret_max_m is not None], dtype=float)
        flag_counts: dict[str, int] = {}
        for r in recs:
            for fl in r.uncertainty_flags:
                flag_counts[fl] = flag_counts.get(fl, 0) + 1
        return {
            "analysis_id": analysis_id,
            "revision_id": rev.revision_id,
            "total_boulders": len(recs),
            "heights_available_count": sum(1 for r in recs if r.height_m is not None),
            "heights_null_count": sum(1 for r in recs if r.height_m is None),
            "equivalent_diameter_m": summarize_array_stats(eq),
            "feret_max_m": summarize_array_stats(fer),
            "uncertainty_flag_counts": flag_counts,
        }

    def get_boulder_spatial(self, analysis_id: str) -> dict[str, Any]:
        session = self._science.ensure_session_loaded(analysis_id)
        rev = session.revision_history.active_revision
        feats = []
        for r in rev.active_records:
            if r.polygon_lunar_lon_lat_deg:
                ring = [list(pt) for pt in r.polygon_lunar_lon_lat_deg]
                if ring[0] != ring[-1]:
                    ring.append(ring[0])
                geom: dict[str, Any] | None = {"type": "Polygon", "coordinates": [ring]}
            else:
                geom = None
            feats.append(
                {
                    "type": "Feature",
                    "id": r.boulder_id,
                    "geometry": geom,
                    "properties": {
                        "boulder_id": r.boulder_id,
                        "equivalent_diameter_m": r.equivalent_diameter_m,
                        "feret_max_m": r.feret_max_m,
                        "area_m2": r.area_m2,
                        "height_m": r.height_m,
                        "confidence_raw": r.confidence_raw,
                        "confidence_calibrated": r.confidence_calibrated,
                        "uncertainty_flags": list(r.uncertainty_flags),
                    },
                }
            )
        crs_info = session.source_raster.crs.to_metadata_dict() if session.source_raster.crs else {"crs_id": "image_local", "radius_m": 1_737_400.0}
        return make_lunar_feature_collection(
            features=feats,
            crs_info=crs_info,
            provenance=session.manifest.get("provenance") or {},
            coordinate_system_mode=session.source_raster.coordinate_system_mode,
        )

    def get_hazards_summary(self, analysis_id: str) -> dict[str, Any]:
        row = self._require_row(analysis_id)
        latest = self._hazards.get_latest(analysis_id)
        manifest = row.get("manifest") or self._science.ensure_session_loaded(analysis_id).manifest
        h = (latest or {}).get("hazard_summary") or manifest["hazards"]
        return {
            "analysis_id": analysis_id,
            "revision_id": row["active_revision_id"],
            "hazard_version": int(row["hazard_version"]),
            "threshold_config": h["threshold_config"],
            "area_stats": h["area_stats"],
            "density_summary": h["density_summary"],
            "unioned_mapped_rock_area_m2": h["unioned_mapped_rock_area_m2"],
            "unioned_mapped_rock_fraction": h["unioned_mapped_rock_fraction"],
            "clearance_summary": h["clearance_summary"],
            "safeguard_low_hazard_supported": h["safeguard_low_hazard_supported"],
            "updated_layers": self._artifacts.list_artifacts(analysis_id, kind="export_raster_hazard"),
        }

    def inspect_hazard_cell(
        self,
        analysis_id: str,
        *,
        row: int | None = None,
        col: int | None = None,
        lon_deg: float | None = None,
        lat_deg: float | None = None,
    ) -> dict[str, Any]:
        self._science.ensure_session_loaded(analysis_id)
        try:
            return self._science.engine.inspect_cell(analysis_id, row=row, col=col, lon_deg=lon_deg, lat_deg=lat_deg)
        except (ValueError, IndexError) as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    def recalculate_hazards(self, analysis_id: str, cfg_payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
        """Use cached evidence synchronously (~ms) OR enqueue rebuild job when evidence params change."""
        row = self._require_row(analysis_id)
        async_if_needed = bool(cfg_payload.get("async_if_rebuild_required", True))
        new_cfg = hazard_config_from_api_payload(cfg_payload)
        hdict = {k: v for k, v in cfg_payload.items() if k != "async_if_rebuild_required"}

        session = self._science.ensure_session_loaded(analysis_id)
        old_ev_key = session.hazard_result.classification.threshold_config.evidence_key_dict()
        new_ev_key = new_cfg.evidence_key_dict()
        needs_evidence_rebuild = old_ev_key != new_ev_key

        if needs_evidence_rebuild and async_if_needed:
            job, _ = self._jobs.enqueue_job(
                analysis_id=analysis_id,
                job_type="RECALCULATE_HAZARDS",
                payload={"hazard_configuration": hdict},
                allow_duplicate_active=False,
            )
            return (
                {
                    "mode": "async_evidence_rebuild",
                    "analysis_id": analysis_id,
                    "hazard_version": int(row["hazard_version"]),
                    "revision_id": row["active_revision_id"],
                    "job_id": job["job_id"],
                    "ai_inference_reexecuted": False,
                    "hazard_summary": None,
                },
                status.HTTP_202_ACCEPTED,
            )

        with self._science.lock_for(analysis_id):
            t0 = time.perf_counter()
            updated = self._science.engine.recalculate_hazards(analysis_id, new_cfg)
            dur_ms = (time.perf_counter() - t0) * 1000.0
            cur_row = self._require_row(analysis_id)
            new_ver = int(cur_row["hazard_version"]) + 1
            self._science.persist_completed_session(updated, hazard_version=new_ver, job_id=cur_row.get("latest_job_id"))
            summary = {
                **self.get_hazards_summary(analysis_id),
                "cache_hit": bool(updated.hazard_result.cache_hit),
                "ai_inference_reexecuted": False,
                "processing_duration_ms": round(dur_ms, 3),
            }
            return (
                {
                    "mode": "synchronous_cached",
                    "analysis_id": analysis_id,
                    "hazard_version": new_ver,
                    "revision_id": updated.revision_history.active_revision.revision_id,
                    "job_id": None,
                    "ai_inference_reexecuted": False,
                    "hazard_summary": summary,
                },
                status.HTTP_200_OK,
            )

    def assess_mission(self, analysis_id: str, mission_payload: dict[str, Any]) -> dict[str, Any]:
        self._require_row(analysis_id)
        mreq = MissionRequirements(**mission_payload)
        with self._science.lock_for(analysis_id):
            self._science.ensure_session_loaded(analysis_id)
            t0 = time.perf_counter()
            updated = self._science.engine.assess_mission_compatibility(analysis_id, mreq)
            dur_ms = (time.perf_counter() - t0) * 1000.0
            cur_row = self._require_row(analysis_id)
            self._science.persist_completed_session(updated, hazard_version=int(cur_row["hazard_version"]), job_id=cur_row.get("latest_job_id"))
            return {
                "analysis_id": analysis_id,
                "revision_id": updated.revision_history.active_revision.revision_id,
                "mission_compatibility": updated.manifest["mission_compatibility"],
                "processing_duration_ms": round(dur_ms, 3),
            }

    def get_manifest_section(self, analysis_id: str, section: str) -> dict[str, Any]:
        row = self._require_row(analysis_id)
        manifest = row.get("manifest") or self._science.ensure_session_loaded(analysis_id).manifest
        if section == "evidence":
            if row.get("evidence"):
                return row["evidence"]
            return self._science.engine.get_evidence_dashboard(analysis_id)
        if section in manifest:
            return dict(manifest[section])
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown section '{section}'.")

    def list_revisions(self, analysis_id: str) -> list[dict[str, Any]]:
        self._require_row(analysis_id)
        return [r["summary"] for r in self._revisions.list_for_analysis(analysis_id)]

    def submit_review_revision(
        self,
        analysis_id: str,
        *,
        expected_parent_revision_id: str,
        summary_reason: str,
        actions: list[dict[str, Any]],
        actor_identity: dict[str, Any],
        is_demonstration_only: bool = False,
    ) -> dict[str, Any]:
        """Enforce optimistic revision concurrency (409 Conflict), polygon limits & dispatch revision job."""
        max_verts = self._settings.max_polygon_vertices
        for act in actions:
            for poly_field in ("polygon_px", "unusable_polygon_px"):
                pts = act.get(poly_field)
                if pts is not None:
                    if len(pts) < 3:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"Review {poly_field} requires at least 3 vertices.",
                        )
                    if len(pts) > max_verts:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"Review {poly_field} has {len(pts)} vertices, exceeding max_polygon_vertices={max_verts}.",
                        )
        with self._science.lock_for(analysis_id):
            row = self._require_row(analysis_id)
            cur_rev = row["active_revision_id"]
            if cur_rev != expected_parent_revision_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Concurrent revision conflict: expected parent_revision_id='{expected_parent_revision_id}', "
                        f"but current active revision is '{cur_rev}'."
                    ),
                )
            job, _ = self._jobs.enqueue_job(
                analysis_id=analysis_id,
                job_type="APPLY_REVIEW_REVISION",
                payload={
                    "reviewer_id": str(actor_identity["actor_id"]),
                    "summary_reason": summary_reason,
                    "actions": actions,
                    "is_demonstration_only": is_demonstration_only,
                },
            )
            return {
                "analysis_id": analysis_id,
                "job_id": job["job_id"],
                "previous_revision_id": cur_rev,
                "target_status": job["status"],
                "actor_identity": actor_identity,
            }

    def restore_revision(
        self,
        analysis_id: str,
        target_revision_id: str,
        *,
        expected_parent_revision_id: str,
        reason: str,
        actor_identity: dict[str, Any],
        is_demonstration_only: bool = False,
    ) -> dict[str, Any]:
        with self._science.lock_for(analysis_id):
            row = self._require_row(analysis_id)
            cur_rev = row["active_revision_id"]
            if cur_rev != expected_parent_revision_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Concurrent restore conflict: expected '{expected_parent_revision_id}', active is '{cur_rev}'.",
                )
            if self._revisions.get_revision(analysis_id, target_revision_id) is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Unknown revision_id '{target_revision_id}' for analysis '{analysis_id}'.",
                )
            job, _ = self._jobs.enqueue_job(
                analysis_id=analysis_id,
                job_type="RESTORE_REVISION",
                payload={
                    "target_revision_id": target_revision_id,
                    "reviewer_id": str(actor_identity["actor_id"]),
                    "reason": reason,
                    "is_demonstration_only": is_demonstration_only,
                },
            )
            return {
                "analysis_id": analysis_id,
                "job_id": job["job_id"],
                "previous_revision_id": cur_rev,
                "target_status": job["status"],
                "actor_identity": actor_identity,
            }

    def request_export(self, analysis_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_row(analysis_id)
        job, _ = self._jobs.enqueue_job(
            analysis_id=analysis_id,
            job_type="GENERATE_EXPORT",
            payload=payload,
        )
        return {"analysis_id": analysis_id, "job_id": job["job_id"], "status": job["status"]}

    def _filter_records(
        self,
        rev: Any,
        *,
        min_confidence: float | None,
        min_diameter_m: float | None,
        max_diameter_m: float | None,
        diameter_metric: str,
        quality_flag: str | None,
        review_status: str | None,
        bbox_px: tuple[float, float, float, float] | None,
    ) -> list[Any]:
        accepted_set = set(rev.accepted_boulder_ids)
        uncertain_set = set(rev.uncertain_boulder_ids)
        added_set = set(rev.human_added_boulder_ids)
        edited_set = set(rev.edited_boulder_ids)

        out = []
        for r in rev.active_records:
            if min_confidence is not None:
                if r.confidence_raw is None or r.confidence_raw < min_confidence:
                    continue
            d_val = r.equivalent_diameter_m if diameter_metric == "equivalent_diameter_m" else r.feret_max_m
            if min_diameter_m is not None and (d_val is None or d_val < min_diameter_m):
                continue
            if max_diameter_m is not None and (d_val is None or d_val > max_diameter_m):
                continue
            if quality_flag and quality_flag not in r.uncertainty_flags:
                continue
            if review_status:
                rs = review_status.strip().lower()
                if rs == "accepted":
                    if r.boulder_id not in accepted_set:
                        continue
                elif rs == "uncertain":
                    if r.boulder_id not in uncertain_set:
                        continue
                elif rs == "human_added":
                    if r.boulder_id not in added_set:
                        continue
                elif rs == "edited":
                    if r.boulder_id not in edited_set:
                        continue
                elif rs == "unreviewed":
                    if r.boulder_id in accepted_set or r.boulder_id in uncertain_set or r.boulder_id in added_set:
                        continue
                else:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Unsupported review_status='{review_status}'.",
                    )
            if bbox_px is not None:
                cx, cy = r.pixel_centroid[0], r.pixel_centroid[1]
                if not (bbox_px[0] <= cx <= bbox_px[2] and bbox_px[1] <= cy <= bbox_px[3]):
                    continue
            out.append(r)
        return out

    def _require_row(self, analysis_id: str) -> dict[str, Any]:
        row = self._analyses.get(analysis_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown analysis_id: {analysis_id}")
        return row

    def _summary_row(self, r: dict[str, Any]) -> dict[str, Any]:
        return {
            "analysis_id": r["analysis_id"],
            "dataset_id": r["dataset_id"],
            "model_id": r["model_id"],
            "inference_profile": r["inference_profile"],
            "execution_mode": r["execution_mode"],
            "execution_state": r["execution_state"],
            "active_revision_id": r["active_revision_id"],
            "hazard_version": int(r["hazard_version"]),
            "latest_job_id": r.get("latest_job_id"),
            "is_demonstration": bool(r["is_demonstration"]),
            "created_utc": r["created_utc"],
            "updated_utc": r["updated_utc"],
        }
