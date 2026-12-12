"""Directional boulder-shadow spatial association using STRtree & anti-solar vectors (Task 05)."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Literal, Sequence

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.strtree import STRtree

from science.geospatial.coordinates import AffineTransform2D
from science.photometry.shadow_detection import CandidateShadowDetectionResult, ShadowCandidateComponent
from science.photometry.solar_geometry import SolarGeometrySpec, shadow_vectors_for_raster
from science.schemas.contracts import BoulderCatalogueRecord

AssociationStatus = Literal[
    "DIRECTION_CONSISTENT",
    "AMBIGUOUS",
    "SHADOW_NOT_FOUND",
    "MULTIPLE_CANDIDATES",
    "SHADOW_CLIPPED",
    "SOLAR_GEOMETRY_UNAVAILABLE",
]


@dataclass(frozen=True)
class BoulderShadowAssociation:
    """Explicit evidence linking one boulder polygon to zero, one, or multiple shadow components."""

    boulder_id: str
    status: AssociationStatus
    matched_component_id: int | None
    candidate_component_ids: tuple[int, ...]
    alignment_cosine: float | None
    edge_gap_px: float | None
    width_ratio: float | None
    flags: tuple[str, ...]
    note: str


@dataclass(frozen=True)
class SceneShadowAssociationResult:
    """Full association audit preserving raw evidence for human verification."""

    solar_geometry: SolarGeometrySpec
    associations: dict[str, BoulderShadowAssociation]
    status_counts: dict[str, int]
    runtime_ms: float


def associate_boulders_with_shadows(
    records: Sequence[BoulderCatalogueRecord],
    shadow_detection: CandidateShadowDetectionResult,
    *,
    solar_geometry: SolarGeometrySpec,
    transform: AffineTransform2D,
    max_search_length_px: float = 120.0,
    min_alignment_cos: float = 0.70,  # ~45 deg cone around anti-solar vector
    max_edge_gap_px: float = 4.5,
) -> SceneShadowAssociationResult:
    """Associate dark components cleanly along anti-solar direction via STRtree."""
    t0 = time.perf_counter()
    assocs: dict[str, BoulderShadowAssociation] = {}
    counts: dict[str, int] = {
        "DIRECTION_CONSISTENT": 0,
        "AMBIGUOUS": 0,
        "SHADOW_NOT_FOUND": 0,
        "MULTIPLE_CANDIDATES": 0,
        "SHADOW_CLIPPED": 0,
        "SOLAR_GEOMETRY_UNAVAILABLE": 0,
    }

    if not solar_geometry.available:
        for rec in records:
            counts["SOLAR_GEOMETRY_UNAVAILABLE"] += 1
            assocs[rec.boulder_id] = BoulderShadowAssociation(
                boulder_id=rec.boulder_id,
                status="SOLAR_GEOMETRY_UNAVAILABLE",
                matched_component_id=None,
                candidate_component_ids=(),
                alignment_cosine=None,
                edge_gap_px=None,
                width_ratio=None,
                flags=("SOLAR_GEOMETRY_UNAVAILABLE",),
                note=solar_geometry.reason,
            )
        return SceneShadowAssociationResult(
            solar_geometry=solar_geometry,
            associations=assocs,
            status_counts=counts,
            runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        )

    vecs = shadow_vectors_for_raster(solar_geometry, transform)
    dx_s, dy_s = float(vecs["shadow_unit_pixel_col_row"][0]), float(vecs["shadow_unit_pixel_col_row"][1])
    perp_x, perp_y = -dy_s, dx_s

    valid_cands = [
        c for c in shadow_detection.candidates if c.classification != "CRATER_OR_TERRAIN_SCALE_DARK"
    ]
    if not valid_cands:
        for rec in records:
            counts["SHADOW_NOT_FOUND"] += 1
            assocs[rec.boulder_id] = BoulderShadowAssociation(
                boulder_id=rec.boulder_id,
                status="SHADOW_NOT_FOUND",
                matched_component_id=None,
                candidate_component_ids=(),
                alignment_cosine=None,
                edge_gap_px=None,
                width_ratio=None,
                flags=("NO_COMPACT_DARK_COMPONENTS",),
                note="No compact candidate shadow components detected in image.",
            )
        return SceneShadowAssociationResult(
            solar_geometry=solar_geometry,
            associations=assocs,
            status_counts=counts,
            runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        )

    cand_polys = [c.polygon_px for c in valid_cands]
    tree = STRtree(cand_polys)

    for rec in records:
        if len(rec.polygon_px) < 3:
            counts["SHADOW_NOT_FOUND"] += 1
            assocs[rec.boulder_id] = BoulderShadowAssociation(
                boulder_id=rec.boulder_id,
                status="SHADOW_NOT_FOUND",
                matched_component_id=None,
                candidate_component_ids=(),
                alignment_cosine=None,
                edge_gap_px=None,
                width_ratio=None,
                flags=("INVALID_BOULDER_POLYGON",),
                note="Boulder polygon missing.",
            )
            continue

        b_poly = Polygon(rec.polygon_px)
        cx, cy = float(rec.pixel_centroid[0]), float(rec.pixel_centroid[1])
        b_rad = max(2.0, 0.75 * float(rec.feret_max_px))
        # Directional corridor polygon extending downstream along anti-solar vector (dx_s, dy_s)
        reach = min(max_search_length_px, max(20.0, 8.0 * float(rec.feret_max_px)))
        corridor = Polygon([
            (cx - perp_x * b_rad, cy - perp_y * b_rad),
            (cx + perp_x * b_rad, cy + perp_y * b_rad),
            (cx + dx_s * reach + perp_x * b_rad * 1.35, cy + dy_s * reach + perp_y * b_rad * 1.35),
            (cx + dx_s * reach - perp_x * b_rad * 1.35, cy + dy_s * reach - perp_y * b_rad * 1.35),
        ])

        hit_idxs = tree.query(corridor)
        scored: list[tuple[ShadowCandidateComponent, float, float, float]] = []
        for idx in hit_idxs:
            cand = valid_cands[int(idx)]
            if not cand.polygon_px.intersects(corridor):
                continue
            gap = float(b_poly.distance(cand.polygon_px))
            if gap > max_edge_gap_px + b_rad:
                continue
            vx = cand.centroid_px[0] - cx
            vy = cand.centroid_px[1] - cy
            dist_c = math.hypot(vx, vy)
            cos_align = (vx * dx_s + vy * dy_s) / dist_c if dist_c > 1e-6 else 0.0
            if cos_align < min_alignment_cos:
                continue
            width_ratio = cand.minor_axis_px / max(1.0, float(rec.feret_min_px or rec.feret_max_px))
            scored.append((cand, cos_align, gap, width_ratio))

        if not scored:
            counts["SHADOW_NOT_FOUND"] += 1
            assocs[rec.boulder_id] = BoulderShadowAssociation(
                boulder_id=rec.boulder_id,
                status="SHADOW_NOT_FOUND",
                matched_component_id=None,
                candidate_component_ids=(),
                alignment_cosine=None,
                edge_gap_px=None,
                width_ratio=None,
                flags=("NO_SHADOW_IN_ANTISOLAR_CONE",),
                note="No dark component satisfied anti-solar directional and proximity criteria.",
            )
            continue

        # Rank primarily by proximity + directional cosine (heuristic tie-break only, never probability)
        scored.sort(key=lambda item: (item[2], -item[1]))
        cand_ids = tuple(item[0].component_id for item in scored)
        best_cand, best_cos, best_gap, best_wr = scored[0]

        flags: list[str] = []
        if best_cand.touches_image_edge:
            flags.append("SHADOW_TOUCHES_IMAGE_EDGE")
            status: AssociationStatus = "SHADOW_CLIPPED"
            note = f"Shadow candidate {best_cand.component_id} clipped by image boundary."
        elif best_cand.classification == "AMBIGUOUS_LOW_CONTRAST":
            flags.append("LOW_CONTRAST_BOUNDARY")
            status = "AMBIGUOUS"
            note = f"Matched dark component {best_cand.component_id} has ambiguous low boundary contrast."
        elif len(scored) > 1 and (
            (scored[1][2] - best_gap) <= 5.0
            or best_cand.polygon_px.distance(scored[1][0].polygon_px) <= 8.0
        ):
            flags.append("MULTIPLE_CANDIDATES_NEARBY")
            status = "MULTIPLE_CANDIDATES"
            note = f"Multiple dark components {cand_ids} compete inside anti-solar search corridor."
        elif best_wr > 3.5:
            flags.append("WIDTH_MISMATCH_MERGED_SHADOW")
            status = "AMBIGUOUS"
            note = f"Candidate shadow width ratio ({best_wr:.2f}x) suggests merged crater/neighbor shadow."
        else:
            status = "DIRECTION_CONSISTENT"
            note = f"Anti-solar alignment cos={best_cos:.3f}, edge_gap={best_gap:.2f} px."

        counts[status] += 1
        assocs[rec.boulder_id] = BoulderShadowAssociation(
            boulder_id=rec.boulder_id,
            status=status,
            matched_component_id=best_cand.component_id,
            candidate_component_ids=cand_ids,
            alignment_cosine=round(best_cos, 4),
            edge_gap_px=round(best_gap, 3),
            width_ratio=round(best_wr, 3),
            flags=tuple(flags),
            note=note,
        )

    return SceneShadowAssociationResult(
        solar_geometry=solar_geometry,
        associations=assocs,
        status_counts=counts,
        runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
    )
