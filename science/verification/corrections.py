"""Human verification revision engine & localized physical measurement recalculation (Tasks 04 & 05)."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Sequence

from science.geospatial.raster import RasterProduct
from science.geospatial.registration import MultiLayerRegistrationResult, sample_layers_at_points
from science.measurements.geometry import compute_polygon_measurements, default_detectability_note
from science.measurements.uncertainty import assess_boulder_uncertainty
from science.schemas.contracts import BoulderCatalogueRecord
from science.verification.revisions import (
    DetectionRevision,
    ReviewActionInput,
    ReviewActionRecord,
    VerificationRevisionHistory,
    compute_records_digest,
    utc_now_iso,
)
from science.verification.validation import validate_review_actions


def _remeasure_polygon_record(
    *,
    boulder_id: str,
    polygon_px: list[list[float]],
    baseline_history: VerificationRevisionHistory,
    dem: RasterProduct | None,
    coverage: RasterProduct | None,
    registration: MultiLayerRegistrationResult | None,
    confidence_raw: float | None,
    confidence_calibrated: float | None,
    extra_flags: Sequence[str],
    extra_provenance: dict[str, Any],
) -> BoulderCatalogueRecord:
    """Recompute exact AEQD & DEM metrics for edited or manually added polygons without running AI."""
    base = baseline_history.baseline_analysis
    raster = base.source_raster
    s02 = base.stage02

    meas = compute_polygon_measurements(
        polygon_px,
        image_width=raster.width,
        image_height=raster.height,
        transform=raster.transform,
        crs=raster.crs,
        local_aeqd=None,
        assumed_gsd_m_per_px=raster.nominal_gsd_m_per_px if not raster.georeferenced else None,
    )

    elev_m = None
    slope_deg = None
    cov_valid = None
    dem_gsd_m = registration.dem_native_gsd_m if registration else (dem.nominal_gsd_m_per_px if dem else None)
    reg_offset_m = (
        registration.alignment_reports["dem"].origin_offset_m
        if (registration and "dem" in registration.alignment_reports)
        else raster.gcp_rmse_m
    )
    if registration is not None and dem is not None and meas.projected_centroid_m is not None:
        sampled = sample_layers_at_points(
            [(meas.projected_centroid_m[0], meas.projected_centroid_m[1])],
            dem=dem,
            reg_result=registration,
            coverage=coverage,
        )
        if sampled:
            elev_m = sampled[0].get("dem_elevation_m")
            slope_deg = sampled[0].get("dem_slope_deg")
            cov_valid = sampled[0].get("coverage_valid")

    unc = assess_boulder_uncertainty(
        confidence_raw=confidence_raw if confidence_raw is not None else 0.0,
        confidence_calibrated=confidence_calibrated,
        gsd_x_m=raster.gsd_x_m_per_px,
        gsd_y_m=raster.gsd_y_m_per_px,
        native_max_dim_px=meas.bbox_max_dim_px,
        area_m2=meas.area_m2,
        perimeter_m=meas.perimeter_m,
        equivalent_diameter_m=meas.equivalent_diameter_m,
        geometry_valid_raw=meas.geometry_valid_raw,
        geometry_repaired=meas.geometry_repaired,
        boundary_clipped=meas.boundary_clipped,
        georeferenced=raster.georeferenced,
        rotated_affine=bool(raster.transform and raster.transform.is_rotated),
        dem_gsd_m=dem_gsd_m,
        registration_offset_m=reg_offset_m,
        coverage_valid=cov_valid,
        scientifically_optimized=s02.scientifically_optimized,
    )

    flags = list(dict.fromkeys([*unc.flags, *extra_flags]))
    unc_dict = unc.to_dict()
    unc_dict["flags"] = flags
    crs_label = raster.crs.crs_id if raster.crs is not None else None

    return BoulderCatalogueRecord(
        boulder_id=boulder_id,
        source_image=str(raster.path.name),
        model_id=s02.model_id,
        checkpoint_sha256=s02.checkpoint_sha256,
        profile_id=s02.profile_id,
        confidence_raw=confidence_raw,  # Strictly None for human-added!
        confidence_calibrated=confidence_calibrated,
        bbox_px=list(meas.bbox_px),
        polygon_px=meas.polygon_px,
        pixel_centroid=meas.pixel_centroid,
        projected_centroid_m=meas.projected_centroid_m,
        lunar_lon_lat_deg=meas.lunar_lon_lat_deg,
        crs=crs_label if raster.georeferenced else None,
        gsd_m_per_px=round(raster.nominal_gsd_m_per_px, 6) if raster.nominal_gsd_m_per_px else None,
        pixel_area=meas.pixel_area,
        area_m2=meas.area_m2,
        feret_max_px=meas.feret_max_px,
        feret_max_m=meas.feret_max_m,
        feret_min_px=meas.feret_min_px,
        feret_min_m=meas.feret_min_m,
        equivalent_diameter_px=meas.equivalent_diameter_px,
        equivalent_diameter_m=meas.equivalent_diameter_m,
        major_axis_m=meas.major_axis_m,
        minor_axis_m=meas.minor_axis_m,
        aspect_ratio=meas.aspect_ratio,
        perimeter_m=meas.perimeter_m,
        height_m=None,
        dem_elevation_m=elev_m,
        dem_slope_deg=slope_deg,
        coverage_valid=cov_valid,
        uncertainty_flags=flags,
        detectability_note=default_detectability_note(raster.nominal_gsd_m_per_px, meas.bbox_max_dim_px),
        provenance={
            "source_sha256": raster.sha256,
            "ingestion_tier": raster.tier,
            "coordinate_system_mode": raster.coordinate_system_mode,
            "model_id": s02.model_id,
            "checkpoint_sha256": s02.checkpoint_sha256,
            "profile_id": s02.profile_id,
            "method": s02.method,
            "g1_status": s02.g1_status,
            "scientifically_optimized": s02.scientifically_optimized,
            **extra_provenance,
        },
        polygon_projected_m=meas.polygon_projected_m,
        polygon_lunar_lon_lat_deg=meas.polygon_lunar_lon_lat_deg,
        uncertainty=unc_dict,
        raw_detection_snapshot={},
    )


def apply_human_verification_revision(
    history: VerificationRevisionHistory,
    actions: Sequence[ReviewActionInput],
    *,
    reviewer_id: str,
    summary_reason: str = "Human verification revision batch",
    dem: RasterProduct | None = None,
    coverage: RasterProduct | None = None,
    registration: MultiLayerRegistrationResult | None = None,
    is_demonstration_only: bool = False,
) -> DetectionRevision:
    """Apply validated manual actions into an immutable new `DetectionRevision` without AI re-run."""
    prev = history.active_revision
    validate_review_actions(actions, reviewer_id=reviewer_id, current_revision=prev)

    next_num = len(history.revisions)
    ts = utc_now_iso()
    base = history.baseline_analysis
    src_name = base.source_raster.path.name
    model_id = base.stage02.model_id
    ckpt_sha = base.stage02.checkpoint_sha256

    rec_by_id: dict[str, BoulderCatalogueRecord] = {r.boulder_id: r for r in prev.active_records}
    order_ids: list[str] = [r.boulder_id for r in prev.active_records]

    rejected = set(prev.rejected_boulder_ids)
    accepted = set(prev.accepted_boulder_ids)
    uncertain = set(prev.uncertain_boulder_ids)
    human_added = set(prev.human_added_boulder_ids)
    edited = set(prev.edited_boulder_ids)
    unusable_areas = list(prev.unusable_areas_px)
    notes_list = list(prev.reviewer_notes)

    stale_set: set[str] = set()
    recorded_actions: list[ReviewActionRecord] = []
    prelim_rev_id = f"rev_{next_num:04d}_pending"

    add_seq = len(human_added) + 1
    for idx, act in enumerate(actions):
        poly_before = None
        poly_after = None
        if act.action == "accept_detection":
            assert act.target_boulder_id is not None
            accepted.add(act.target_boulder_id)
            uncertain.discard(act.target_boulder_id)
            cur = rec_by_id[act.target_boulder_id]
            new_flags = list(dict.fromkeys([*cur.uncertainty_flags, "HUMAN_ACCEPTED_NOT_INDEPENDENT_GROUND_TRUTH"]))
            rec_by_id[act.target_boulder_id] = replace(cur, uncertainty_flags=new_flags)
            stale_set.update(["uncertainty"])
        elif act.action == "reject_false_positive":
            assert act.target_boulder_id is not None
            cur = rec_by_id.pop(act.target_boulder_id)
            poly_before = cur.polygon_px
            order_ids = [bid for bid in order_ids if bid != act.target_boulder_id]
            rejected.add(act.target_boulder_id)
            accepted.discard(act.target_boulder_id)
            uncertain.discard(act.target_boulder_id)
            stale_set.update(["hazards", "uncertainty", "photometry", "population"])
        elif act.action == "mark_uncertain":
            assert act.target_boulder_id is not None
            uncertain.add(act.target_boulder_id)
            accepted.discard(act.target_boulder_id)
            cur = rec_by_id[act.target_boulder_id]
            new_flags = list(dict.fromkeys([*cur.uncertainty_flags, "HUMAN_MARKED_UNCERTAIN"]))
            rec_by_id[act.target_boulder_id] = replace(cur, uncertainty_flags=new_flags)
            stale_set.update(["hazards", "uncertainty", "population"])
        elif act.action == "edit_polygon":
            assert act.target_boulder_id is not None and act.polygon_px is not None
            cur = rec_by_id[act.target_boulder_id]
            poly_before = cur.polygon_px
            poly_after = [[round(float(p[0]), 3), round(float(p[1]), 3)] for p in act.polygon_px]
            edited.add(act.target_boulder_id)
            rec_by_id[act.target_boulder_id] = _remeasure_polygon_record(
                boulder_id=act.target_boulder_id,
                polygon_px=poly_after,
                baseline_history=history,
                dem=dem,
                coverage=coverage,
                registration=registration,
                confidence_raw=cur.confidence_raw,
                confidence_calibrated=cur.confidence_calibrated,
                extra_flags=("HUMAN_EDITED_POLYGON", "HUMAN_REVIEWED_NOT_INDEPENDENT_GROUND_TRUTH"),
                extra_provenance={
                    "verification_source": "human_polygon_edit",
                    "original_ai_polygon_px": cur.polygon_px,
                    "original_ai_confidence_raw": cur.confidence_raw,
                    "reviewer_id": reviewer_id,
                    "is_demonstration_only": is_demonstration_only,
                },
            )
            stale_set.update(["hazards", "uncertainty", "photometry", "population"])
        elif act.action == "add_missed_boulder":
            assert act.polygon_px is not None
            new_bid = act.target_boulder_id or f"{base.source_raster.path.stem}_manual_h{add_seq:04d}"
            while new_bid in rec_by_id:
                add_seq += 1
                new_bid = f"{base.source_raster.path.stem}_manual_h{add_seq:04d}"
            add_seq += 1
            poly_after = [[round(float(p[0]), 3), round(float(p[1]), 3)] for p in act.polygon_px]
            human_added.add(new_bid)
            order_ids.append(new_bid)
            rec_by_id[new_bid] = _remeasure_polygon_record(
                boulder_id=new_bid,
                polygon_px=poly_after,
                baseline_history=history,
                dem=dem,
                coverage=coverage,
                registration=registration,
                confidence_raw=None,  # NEVER fabricate AI confidence!
                confidence_calibrated=None,
                extra_flags=("HUMAN_ADDED_NO_AI_CONFIDENCE", "HUMAN_REVIEWED_NOT_INDEPENDENT_GROUND_TRUTH"),
                extra_provenance={
                    "verification_source": "manual_human_addition",
                    "confidence_source": "none_manual_addition",
                    "reviewer_id": reviewer_id,
                    "is_demonstration_only": is_demonstration_only,
                },
            )
            stale_set.update(["hazards", "uncertainty", "photometry", "population"])
        elif act.action == "mark_unusable_area":
            assert act.unusable_polygon_px is not None
            unusable_areas.append(
                {
                    "area_id": f"unusable_{len(unusable_areas) + 1:03d}",
                    "polygon_px": [[round(float(p[0]), 3), round(float(p[1]), 3)] for p in act.unusable_polygon_px],
                    "reviewer_id": reviewer_id,
                    "timestamp_utc": ts,
                    "reason": act.reason,
                    "is_demonstration_only": is_demonstration_only,
                }
            )
            stale_set.update(["hazards", "uncertainty", "photometry", "population"])
        elif act.action == "add_note":
            notes_list.append(
                {
                    "target_boulder_id": act.target_boulder_id,
                    "reviewer_id": reviewer_id,
                    "timestamp_utc": ts,
                    "reason": act.reason,
                    "notes": act.notes,
                    "is_demonstration_only": is_demonstration_only,
                }
            )

        recorded_actions.append(
            ReviewActionRecord(
                action_id=f"act_{next_num:04d}_{idx:02d}",
                revision_id=prelim_rev_id,
                parent_revision_id=prev.revision_id,
                reviewer_id=reviewer_id,
                timestamp_utc=ts,
                action=act.action,
                target_boulder_id=act.target_boulder_id,
                polygon_px_before=poly_before,
                polygon_px_after=poly_after,
                unusable_polygon_px=act.unusable_polygon_px,
                reason=act.reason,
                notes=act.notes,
                source_image=src_name,
                model_id=model_id,
                checkpoint_sha256=ckpt_sha,
                is_demonstration_only=is_demonstration_only,
            )
        )

    final_records = tuple(rec_by_id[bid] for bid in order_ids)
    digest = compute_records_digest(final_records)
    final_rev_id = f"rev_{next_num:04d}_{digest[:8]}"
    final_actions = tuple(replace(a, revision_id=final_rev_id) for a in recorded_actions)

    rev = DetectionRevision(
        revision_id=final_rev_id,
        parent_revision_id=prev.revision_id,
        revision_number=next_num,
        created_utc=ts,
        reviewer_id=reviewer_id,
        summary_reason=summary_reason,
        actions=final_actions,
        active_records=final_records,
        rejected_boulder_ids=tuple(sorted(rejected)),
        accepted_boulder_ids=tuple(sorted(accepted)),
        uncertain_boulder_ids=tuple(sorted(uncertain)),
        human_added_boulder_ids=tuple(sorted(human_added)),
        edited_boulder_ids=tuple(sorted(edited)),
        unusable_areas_px=tuple(unusable_areas),
        reviewer_notes=tuple(notes_list),
        stale_modules=tuple(sorted(stale_set)),
        catalogue_digest=digest,
        baseline_ai_digest=history.baseline_digest,
        is_demonstration_only=is_demonstration_only,
        human_verified_not_ground_truth=True,
    )
    return history.append_revision(rev)
