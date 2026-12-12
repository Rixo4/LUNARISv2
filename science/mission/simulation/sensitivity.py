"""Conditional touchdown sensitivity analysis reusing shared standard normal variates (Task 13)."""
from __future__ import annotations

from typing import Any

from science.mission.evidence import MissionEvidenceBundle, assemble_mission_evidence_from_session
from science.mission.profiles import SpacecraftProfile
from science.mission.simulation.contracts import TouchdownDistributionSpec
from science.mission.simulation.distributions import transform_standard_normal_variates
from science.mission.simulation.exposure import summarize_exposure_metrics
from science.mission.simulation.geometry_evaluation import evaluate_touchdown_batch_exact
from science.mission.simulation.sampling import TouchdownSampleBatch


def run_touchdown_sensitivity_suite(
    session: Any | None,
    base_evidence: MissionEvidenceBundle,
    base_profile: SpacecraftProfile,
    base_dist: TouchdownDistributionSpec,
    target_pose_xy_theta: tuple[float, float, float],
    shared_batch: TouchdownSampleBatch,
) -> list[dict[str, Any]]:
    """Evaluate conditional assumption variations reusing `shared_batch.z_xy/z_theta` without rerunning AI."""
    x_m, y_m, theta_deg = target_pose_xy_theta
    specs: list[tuple[str, str, SpacecraftProfile, TouchdownDistributionSpec, MissionEvidenceBundle]] = []

    # 1. Baseline scenario
    specs.append(("baseline_assumed", "Baseline Scenario", base_profile, base_dist, base_evidence))

    # 2. Tighter touchdown precision (sigma / 2)
    tight_sig_x = round(max(0.25, 0.5 * base_dist.sigma_x_m), 3)
    tight_sig_y = round(max(0.25, 0.5 * base_dist.sigma_y_m), 3)
    specs.append(
        (
            "tighter_sigma",
            f"Tighter Dispersion ({tight_sig_x}x{tight_sig_y} m)",
            base_profile,
            TouchdownDistributionSpec(
                **{
                    **base_dist.__dict__,
                    "distribution_id": f"{base_dist.distribution_id}_tight",
                    "sigma_x_m": tight_sig_x,
                    "sigma_y_m": tight_sig_y,
                }
            ),
            base_evidence,
        )
    )

    # 3. Wider dispersion (2x sigma)
    wide_sig_x = round(min(25.0, max(1.0, 2.0 * base_dist.sigma_x_m)), 3)
    wide_sig_y = round(min(25.0, max(1.0, 2.0 * base_dist.sigma_y_m)), 3)
    specs.append(
        (
            "wider_sigma",
            f"Wider Dispersion ({wide_sig_x}x{wide_sig_y} m)",
            base_profile,
            TouchdownDistributionSpec(
                **{
                    **base_dist.__dict__,
                    "distribution_id": f"{base_dist.distribution_id}_wide",
                    "sigma_x_m": wide_sig_x,
                    "sigma_y_m": wide_sig_y,
                }
            ),
            base_evidence,
        )
    )

    # 4. Orientation uncertainty (+15 deg std)
    specs.append(
        (
            "orientation_15deg",
            "Orientation Error (+/-15 deg)",
            base_profile,
            TouchdownDistributionSpec(
                **{
                    **base_dist.__dict__,
                    "distribution_id": f"{base_dist.distribution_id}_rot15",
                    "orientation_sigma_deg": 15.0,
                }
            ),
            base_evidence,
        )
    )

    # 5. Expanded clearance margin (+1.0 m)
    specs.append(
        (
            "expanded_margin",
            f"Clearance Margin (+1.0 m -> {base_profile.horizontal_clearance_margin_m + 1.0:.1f} m)",
            SpacecraftProfile(
                **{
                    **base_profile.__dict__,
                    "profile_id": f"{base_profile.profile_id}_mplus1",
                    "horizontal_clearance_margin_m": base_profile.horizontal_clearance_margin_m + 1.0,
                }
            ),
            base_dist,
            base_evidence,
        )
    )

    # 6. Lower obstacle threshold (2.0 m vs 3.0 m) when session available
    alt_obs = 1.5 if base_profile.min_hazardous_obstacle_m >= 2.0 else 3.0
    alt_ev = (
        assemble_mission_evidence_from_session(session, min_hazardous_obstacle_m=alt_obs)
        if session is not None
        else base_evidence
    )
    specs.append(
        (
            "alt_obstacle_threshold",
            f"Obstacle Threshold ({alt_obs:.1f} m)",
            SpacecraftProfile(
                **{
                    **base_profile.__dict__,
                    "profile_id": f"{base_profile.profile_id}_obs{alt_obs}",
                    "min_hazardous_obstacle_m": alt_obs,
                }
            ),
            base_dist,
            alt_ev,
        )
    )

    out: list[dict[str, Any]] = []
    for var_id, label, prof, d_spec, ev in specs:
        dx_m, dy_m, dth = transform_standard_normal_variates(shared_batch.z_xy, shared_batch.z_theta, d_spec)
        raw = evaluate_touchdown_batch_exact(
            prof,
            ev,
            x_m,
            y_m,
            theta_deg,
            dx_m,
            dy_m,
            dth,
            evaluate_terrain_per_sample=False,
        )
        metrics = summarize_exposure_metrics(raw, sampling_method=d_spec.sampling_method)
        out.append(
            {
                "variation_id": var_id,
                "label": label,
                "profile_id": prof.profile_id,
                "sigma_x_m": d_spec.sigma_x_m,
                "sigma_y_m": d_spec.sigma_y_m,
                "orientation_sigma_deg": d_spec.orientation_sigma_deg,
                "clearance_margin_m": prof.horizontal_clearance_margin_m,
                "min_hazardous_obstacle_m": prof.min_hazardous_obstacle_m,
                "p_h": metrics.p_h,
                "p_u": metrics.p_u,
                "p_h_or_u": metrics.p_h_or_u,
                "median_clearance_m": metrics.clearance_quantiles.median_m,
                "p05_clearance_m": metrics.clearance_quantiles.p05_m,
                "sample_count": metrics.sample_count,
                "conditional_note": "Conditional on assumed parameters reusing identical standard normal draws; AI inference not rerun.",
            }
        )
    return out
