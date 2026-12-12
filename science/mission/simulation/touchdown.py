"""Touchdown pose evaluation orchestrator & representative UI sample selection (Tasks 05 & 24)."""
from __future__ import annotations

import numpy as np

from science.mission.evidence import MissionEvidenceBundle
from science.mission.profiles import SpacecraftProfile
from science.mission.simulation.contracts import TouchdownSamplePoint
from science.mission.simulation.geometry_evaluation import (
    ExactTouchdownArrayResult,
    evaluate_touchdown_batch_exact,
)
from science.mission.simulation.sampling import TouchdownSampleBatch


def run_candidate_touchdown_samples(
    profile: SpacecraftProfile,
    evidence: MissionEvidenceBundle,
    nom_x_m: float,
    nom_y_m: float,
    nom_theta_deg: float,
    batch: TouchdownSampleBatch,
    *,
    evaluate_terrain_per_sample: bool = True,
    max_rendered_samples: int = 300,
) -> tuple[ExactTouchdownArrayResult, tuple[TouchdownSamplePoint, ...]]:
    """Run exact SE(2) evaluation across full sample batch & pick deterministic representative visual points."""
    res = evaluate_touchdown_batch_exact(
        profile,
        evidence,
        nom_x_m,
        nom_y_m,
        nom_theta_deg,
        batch.dx_m,
        batch.dy_m,
        batch.dtheta_deg,
        evaluate_terrain_per_sample=evaluate_terrain_per_sample,
    )
    n = int(batch.dx_m.shape[0])
    cats = res.categories()

    # Select deterministic representative subset prioritizing rare event categories (BOTH, H_ONLY, U_ONLY) + evenly strided NEITHER
    idx_both = [i for i, c in enumerate(cats) if c == "BOTH"]
    idx_h = [i for i, c in enumerate(cats) if c == "H_ONLY"]
    idx_u = [i for i, c in enumerate(cats) if c == "U_ONLY"]
    idx_ok = [i for i, c in enumerate(cats) if c == "NEITHER"]

    picked: list[int] = []
    # Reserve slots proportionally so hits are visible even at low exposure rates while honoring full counts separately
    for bucket, cap in ((idx_both, 60), (idx_h, 80), (idx_u, 80)):
        if bucket:
            stride = max(1, len(bucket) // cap)
            picked.extend(bucket[::stride][:cap])
    rem = max(0, max_rendered_samples - len(picked))
    if idx_ok and rem > 0:
        stride = max(1, len(idx_ok) // rem)
        picked.extend(idx_ok[::stride][:rem])
    picked = sorted(set(picked))[:max_rendered_samples]

    rendered: list[TouchdownSamplePoint] = []
    for idx in picked:
        xm = float(res.x_m[idx])
        ym = float(res.y_m[idx])
        px = list(evidence.metric_to_pixel(xm, ym))
        rendered.append(
            TouchdownSamplePoint(
                sample_index=int(idx),
                dx_m=round(float(batch.dx_m[idx]), 4),
                dy_m=round(float(batch.dy_m[idx]), 4),
                dtheta_deg=round(float(batch.dtheta_deg[idx]), 3),
                x_m=round(xm, 4),
                y_m=round(ym, 4),
                theta_deg=round(float(res.theta_deg[idx]), 3),
                px=[round(px[0], 2), round(px[1], 2)],
                event_h=bool(res.event_h[idx]),
                event_u=bool(res.event_u[idx]),
                event_category=cats[idx],
                nominal_clearance_m=round(float(res.nominal_clearance_m[idx]), 4),
                cause_flags=res.cause_flags_per_sample[idx],
            )
        )
    return res, tuple(rendered)
