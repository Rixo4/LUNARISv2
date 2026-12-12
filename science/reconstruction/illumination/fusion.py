"""Visibility-aware multi-illumination evidence fusion preserving source provenance & conflicts (Task 06)."""
from __future__ import annotations

import math
from typing import Any, Sequence

from science.reconstruction.contracts import (
    AssociationState,
    FusedObservationAssociation,
    MultiIlluminationFusionResult,
    RegistrationValidationResult,
    RepeatedObservationRecord,
)
from science.reconstruction.illumination.registration import validate_observation_pair_registration


def _point_in_any_box(x_m: float, y_m: float, boxes: tuple[tuple[float, float, float, float], ...]) -> bool:
    for bminx, bminy, bmaxx, bmaxy in boxes:
        if bminx <= x_m <= bmaxx and bminy <= y_m <= bmaxy:
            return True
    return False


def _point_in_bounds(x_m: float, y_m: float, bounds: tuple[float, float, float, float]) -> bool:
    return bounds[0] <= x_m <= bounds[2] and bounds[1] <= y_m <= bounds[3]


def fuse_repeated_observations(
    observations: Sequence[RepeatedObservationRecord],
    *,
    registration_shifts_xy_m: dict[str, tuple[float, float]] | None = None,
    control_point_residuals_by_obs: dict[str, Sequence[float]] | None = None,
    match_tolerance_m: float = 1.5,
    max_relative_diameter_diff: float = 0.65,
) -> MultiIlluminationFusionResult:
    """Associate per-observation native detections without inventing fused probabilities or dropping conflicts."""
    obs_list = list(observations)
    if len(obs_list) < 2:
        raise ValueError("Multi-illumination fusion requires at least 2 RepeatedObservationRecords.")

    ref = obs_list[0]
    shifts = registration_shifts_xy_m or {}
    residuals = control_point_residuals_by_obs or {}
    is_synth = all(o.is_synthetic for o in obs_list)

    reg_reports: list[RegistrationValidationResult] = []
    usable_targets: dict[str, tuple[RepeatedObservationRecord, RegistrationValidationResult]] = {}

    for tgt in obs_list[1:]:
        rep = validate_observation_pair_registration(
            ref,
            tgt,
            control_point_residuals_m=residuals.get(tgt.observation_id),
            applied_shift_xy_m=shifts.get(tgt.observation_id, (0.0, 0.0)),
        )
        reg_reports.append(rep)
        usable_targets[tgt.observation_id] = (tgt, rep)

    # Transform detections into common reference metric frame preserving original raw confidence values
    def _norm_dets(obs: RepeatedObservationRecord, dx: float, dy: float) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for idx, d in enumerate(obs.detection_records):
            out.append(
                {
                    "obs_id": obs.observation_id,
                    "det_id": str(d.get("boulder_id") or f"{obs.observation_id}_d{idx}"),
                    "x_m": float(d["x_m"]) + dx,
                    "y_m": float(d["y_m"]) + dy,
                    "diameter_m": float(d["diameter_m"]) if d.get("diameter_m") is not None else None,
                    "confidence_raw": float(d["confidence_raw"]) if d.get("confidence_raw") is not None else None,
                    "visibility_obscured": bool(d.get("visibility_obscured", False)),
                }
            )
        return out

    ref_dets = _norm_dets(ref, 0.0, 0.0)
    tgt_entries: list[tuple[RepeatedObservationRecord, RegistrationValidationResult, list[dict[str, Any]]]] = []
    for tgt, rep in usable_targets.values():
        dx, dy = rep.applied_shift_xy_m
        tgt_entries.append((tgt, rep, _norm_dets(tgt, dx, dy)))

    associations: list[FusedObservationAssociation] = []
    matched_tgt_keys: set[tuple[str, str]] = set()
    assoc_idx = 0

    for rd in ref_dets:
        assoc_idx += 1
        rx, ry = rd["x_m"], rd["y_m"]
        rdiam = rd["diameter_m"]

        # Check all valid & invalid targets for association or explicit conflict/insufficiency flags
        src_obs_ids = [ref.observation_id]
        src_det_ids = [rd["det_id"]]
        src_confs = [rd["confidence_raw"]]
        best_state: AssociationState = "unique_supported_observation"
        best_sep: float | None = None
        best_ddiff: float | None = None
        review_req = False
        notes: list[str] = []

        for tgt, rep, tdets in tgt_entries:
            if not rep.usable:
                best_state = "registration_insufficient"
                review_req = True
                notes.append(f"{tgt.observation_id}: {'; '.join(rep.rejection_reasons)}")
                continue

            # Nearest candidate detections within tolerance
            cands = []
            for td in tdets:
                if (tgt.observation_id, td["det_id"]) in matched_tgt_keys:
                    continue
                sep = math.hypot(td["x_m"] - rx, td["y_m"] - ry)
                if sep <= match_tolerance_m:
                    cands.append((sep, td))

            if len(cands) > 1:
                cands.sort(key=lambda item: item[0])
                best_state = "ambiguous_correspondence"
                review_req = True
                best_sep = round(cands[0][0], 4)
                notes.append(f"{len(cands)} detections in {tgt.observation_id} within {match_tolerance_m} m.")
                continue

            if len(cands) == 1:
                sep, td = cands[0]
                matched_tgt_keys.add((tgt.observation_id, td["det_id"]))
                src_obs_ids.append(tgt.observation_id)
                src_det_ids.append(td["det_id"])
                src_confs.append(td["confidence_raw"])
                best_sep = round(sep, 4)

                ddiff = None
                if rdiam is not None and td["diameter_m"] is not None and max(rdiam, td["diameter_m"]) > 0:
                    ddiff = round(abs(rdiam - td["diameter_m"]) / max(rdiam, td["diameter_m"]), 4)
                best_ddiff = ddiff

                if ddiff is not None and ddiff > max_relative_diameter_diff:
                    best_state = "conflicting_observations"
                    review_req = True
                    notes.append(f"Diameter disagreement ({rdiam:.2f} m vs {td['diameter_m']:.2f} m).")
                else:
                    best_state = "matched"
                    notes.append(f"Corroborated across {ref.observation_id} and {tgt.observation_id} (sep={sep:.3f} m).")
            else:
                # Missing detection in target observation: check whether target covered or obscured location!
                shifted_bounds = (
                    tgt.bounds_projected_m[0] + rep.applied_shift_xy_m[0],
                    tgt.bounds_projected_m[1] + rep.applied_shift_xy_m[1],
                    tgt.bounds_projected_m[2] + rep.applied_shift_xy_m[0],
                    tgt.bounds_projected_m[3] + rep.applied_shift_xy_m[1],
                )
                if not _point_in_bounds(rx, ry, shifted_bounds):
                    notes.append(f"Outside coverage of {tgt.observation_id}; kept as unique supported detection.")
                elif _point_in_any_box(rx, ry, tgt.obscured_regions_xy_m) or rd["visibility_obscured"]:
                    best_state = "visibility_insufficient"
                    notes.append(f"Location obscured/low-visibility in {tgt.observation_id}; non-detection is NOT disappearance.")
                else:
                    best_state = "conflicting_observations"
                    review_req = True
                    notes.append(f"Visible in {tgt.observation_id} without match (flagging conflict for review, NOT discarding).")

        associations.append(
            FusedObservationAssociation(
                association_id=f"assoc_{assoc_idx:04d}",
                association_state=best_state,
                centroid_x_m=round(rx, 4),
                centroid_y_m=round(ry, 4),
                representative_diameter_m=rdiam,
                source_observation_ids=tuple(src_obs_ids),
                source_detection_ids=tuple(src_det_ids),
                spatial_separation_m=best_sep,
                relative_diameter_diff=best_ddiff,
                review_required=review_req,
                reason=" | ".join(notes) if notes else "Single observation support.",
                raw_confidence_preserved=tuple(src_confs),
            )
        )

    # Preserve unmatched detections seen in usable target strips as conflicting / unique covered observations
    for tgt, rep, tdets in tgt_entries:
        for td in tdets:
            if (tgt.observation_id, td["det_id"]) in matched_tgt_keys:
                continue
            assoc_idx += 1
            tx_m, ty_m = td["x_m"], td["y_m"]
            if not rep.usable:
                st: AssociationState = "registration_insufficient"
                rev = True
                msg = f"Unfused detection in {tgt.observation_id} because registration failed."
            elif _point_in_any_box(tx_m, ty_m, ref.obscured_regions_xy_m) or not _point_in_bounds(tx_m, ty_m, ref.bounds_projected_m):
                st = "visibility_insufficient" if _point_in_any_box(tx_m, ty_m, ref.obscured_regions_xy_m) else "unique_supported_observation"
                rev = False
                msg = f"Seen in {tgt.observation_id}; reference {ref.observation_id} obscured or uncovered."
            else:
                st = "conflicting_observations"
                rev = True
                msg = f"Detected in {tgt.observation_id} where visible reference {ref.observation_id} lacked detection (conflict preserved)."

            associations.append(
                FusedObservationAssociation(
                    association_id=f"assoc_{assoc_idx:04d}",
                    association_state=st,
                    centroid_x_m=round(tx_m, 4),
                    centroid_y_m=round(ty_m, 4),
                    representative_diameter_m=td["diameter_m"],
                    source_observation_ids=(tgt.observation_id,),
                    source_detection_ids=(td["det_id"],),
                    spatial_separation_m=None,
                    relative_diameter_diff=None,
                    review_required=rev,
                    reason=msg,
                    raw_confidence_preserved=(td["confidence_raw"],),
                )
            )

    counts: dict[str, int] = {
        "matched": 0,
        "unique_supported_observation": 0,
        "ambiguous_correspondence": 0,
        "registration_insufficient": 0,
        "visibility_insufficient": 0,
        "conflicting_observations": 0,
    }
    for a in associations:
        counts[a.association_state] = counts.get(a.association_state, 0) + 1

    return MultiIlluminationFusionResult(
        observation_ids=tuple(o.observation_id for o in obs_list),
        is_synthetic_validation=is_synth,
        registration_reports=tuple(reg_reports),
        associations=tuple(associations),
        state_counts=counts,
        usable_evidence_merged=any(r.usable for r in reg_reports),
        scientific_limitations=(
            "Raw detector confidences are preserved per source detection; no probabilities are averaged or fabricated.",
            "Missing detections in shadowed/obscured areas are recorded as visibility_insufficient, never boulder disappearance.",
            "Synthetic fixture validation ONLY (non-lunar ground truth)."
            if is_synth
            else "Conditional multi-illumination fusion requires human review on conflicting associations.",
        ),
    )
