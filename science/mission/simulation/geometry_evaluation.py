"""High-throughput exact Shapely SE(2) touchdown collision & clearance evaluator (Tasks 05, 06, 09, 10)."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from shapely import affinity
from shapely.geometry import Point, Polygon, box

from science.mission.evidence import MissionEvidenceBundle
from science.mission.footprint import CONTACT_DISTANCE_TOL_M, sample_footprint_terrain_stats
from science.mission.geometry import SpacecraftPoseGeometry, build_spacecraft_geometry
from science.mission.profiles import SpacecraftProfile
from science.mission.simulation.contracts import TouchdownEventCategory


@dataclass(frozen=True)
class ExactTouchdownArrayResult:
    """Per-sample exact event flags, cause flags, clearances, and terrain flags."""

    x_m: np.ndarray  # float64 (N,)
    y_m: np.ndarray  # float64 (N,)
    theta_deg: np.ndarray  # float64 (N,)
    event_h: np.ndarray  # bool (N,)
    event_u: np.ndarray  # bool (N,)
    body_collision: np.ndarray  # bool (N,)
    foot_collision: np.ndarray  # bool (N,)
    clearance_violation: np.ndarray  # bool (N,)
    unknown_intersection: np.ndarray  # bool (N,)
    outside_observed: np.ndarray  # bool (N,)
    slope_exceeded: np.ndarray  # bool (N,)
    roughness_exceeded: np.ndarray  # bool (N,)
    nominal_clearance_m: np.ndarray  # float64 (N,)
    cause_flags_per_sample: tuple[tuple[str, ...], ...]

    def categories(self) -> list[TouchdownEventCategory]:
        cats: list[TouchdownEventCategory] = []
        for h, u in zip(self.event_h, self.event_u):
            if h and u:
                cats.append("BOTH")
            elif h:
                cats.append("H_ONLY")
            elif u:
                cats.append("U_ONLY")
            else:
                cats.append("NEITHER")
        return cats


def _poly_max_radius(poly: Any) -> float:
    parts = list(poly.geoms) if hasattr(poly, "geoms") else [poly]
    max_r2 = 0.0
    for g in parts:
        if hasattr(g, "exterior"):
            coords = np.asarray(g.exterior.coords, dtype=np.float64)
            if coords.size > 0:
                max_r2 = max(max_r2, float(np.max(coords[:, 0] ** 2 + coords[:, 1] ** 2)))
    return math.sqrt(max_r2)


def _bounds_array(polys: tuple[Polygon, ...]) -> np.ndarray:
    if not polys:
        return np.zeros((0, 4), dtype=np.float64)
    return np.asarray([p.bounds for p in polys], dtype=np.float64)


def _pose_intersects_poly(pose_poly: Polygon, target_poly: Polygon) -> bool:
    if not pose_poly.intersects(target_poly):
        return False
    return float(pose_poly.intersection(target_poly).area) > CONTACT_DISTANCE_TOL_M or pose_poly.distance(target_poly) <= CONTACT_DISTANCE_TOL_M


def evaluate_touchdown_batch_exact(
    profile: SpacecraftProfile,
    evidence: MissionEvidenceBundle,
    nom_x_m: float,
    nom_y_m: float,
    nom_theta_deg: float,
    dx_m: np.ndarray,
    dy_m: np.ndarray,
    dtheta_deg: np.ndarray,
    *,
    evaluate_terrain_per_sample: bool = True,
    force_naive_exact: bool = False,
) -> ExactTouchdownArrayResult:
    """
    Evaluate N touchdown displacements around `(nom_x_m, nom_y_m, nom_theta_deg)` using exact Shapely geometry.

    Fast NumPy bbox prefiltering strictly preserves identical outputs (`force_naive_exact=True` disables prefilters
    so tests can verify exact bit-for-bit parity).
    """
    n = int(dx_m.shape[0])
    wx = float(nom_x_m) + np.asarray(dx_m, dtype=np.float64)
    wy = float(nom_y_m) + np.asarray(dy_m, dtype=np.float64)
    wtheta = (float(nom_theta_deg) + np.asarray(dtheta_deg, dtype=np.float64)) % 360.0

    event_h = np.zeros(n, dtype=bool)
    event_u = np.zeros(n, dtype=bool)
    body_col = np.zeros(n, dtype=bool)
    foot_col = np.zeros(n, dtype=bool)
    clear_viol = np.zeros(n, dtype=bool)
    unk_inter = np.zeros(n, dtype=bool)
    out_obs = np.zeros(n, dtype=bool)
    slp_exc = np.zeros(n, dtype=bool)
    rgh_exc = np.zeros(n, dtype=bool)
    clearances = np.full(n, 999.0, dtype=np.float64)
    cause_list: list[tuple[str, ...]] = []

    obs_polys = evidence.mapped_obstacle_polys_m
    unk_polys = evidence.unknown_polys_m
    obs_bounds = _bounds_array(obs_polys)
    unk_bounds = _bounds_array(unk_polys)

    # Check if observed_region is a single convex/rectangular full AOI without interior holes for fast interior check
    grid_minx, grid_miny, grid_maxx, grid_maxy = evidence.grid.bounds_projected_m
    fully_observed_rect = bool(np.all(evidence.observed_mask)) and not evidence.observed_region_poly_m.is_empty

    # Build origin template when orientation error is zero or constant (eliminates unary_union + buffer overhead!)
    zero_rot_variance = bool(np.all(np.abs(dtheta_deg) <= 1e-9))
    base_tpl: SpacecraftPoseGeometry = build_spacecraft_geometry(profile, 0.0, 0.0, float(nom_theta_deg))
    r_buf_circ = _poly_max_radius(base_tpl.buffered_envelope_m)
    r_nom_circ = _poly_max_radius(base_tpl.nominal_union_m)
    b_minx, b_miny, b_maxx, b_maxy = base_tpl.buffered_envelope_m.bounds

    # Conservative NumPy chunk prefilters when rotations are fixed and fast path is enabled
    use_fast = (not force_naive_exact) and zero_rot_variance

    if use_fast and obs_bounds.shape[0] > 0:
        # Vectorized AABB check against obstacles in chunks to stay O(1) memory even for N=50k
        cand_obs_hit = np.zeros(n, dtype=bool)
        s_minx = wx + b_minx - CONTACT_DISTANCE_TOL_M
        s_maxx = wx + b_maxx + CONTACT_DISTANCE_TOL_M
        s_miny = wy + b_miny - CONTACT_DISTANCE_TOL_M
        s_maxy = wy + b_maxy + CONTACT_DISTANCE_TOL_M
        ox0, oy0, ox1, oy1 = obs_bounds[:, 0], obs_bounds[:, 1], obs_bounds[:, 2], obs_bounds[:, 3]
        chunk = 1024
        for start in range(0, n, chunk):
            end = min(n, start + chunk)
            ov = (
                (s_minx[start:end, None] <= ox1[None, :])
                & (s_maxx[start:end, None] >= ox0[None, :])
                & (s_miny[start:end, None] <= oy1[None, :])
                & (s_maxy[start:end, None] >= oy0[None, :])
            )
            cand_obs_hit[start:end] = np.any(ov, axis=1)
    else:
        cand_obs_hit = np.ones(n, dtype=bool) if obs_bounds.shape[0] > 0 else np.zeros(n, dtype=bool)

    if use_fast and unk_bounds.shape[0] > 0:
        cand_unk_hit = np.zeros(n, dtype=bool)
        s_minx = wx + b_minx
        s_maxx = wx + b_maxx
        s_miny = wy + b_miny
        s_maxy = wy + b_maxy
        ux0, uy0, ux1, uy1 = unk_bounds[:, 0], unk_bounds[:, 1], unk_bounds[:, 2], unk_bounds[:, 3]
        chunk = 1024
        for start in range(0, n, chunk):
            end = min(n, start + chunk)
            ov = (
                (s_minx[start:end, None] < ux1[None, :])
                & (s_maxx[start:end, None] > ux0[None, :])
                & (s_miny[start:end, None] < uy1[None, :])
                & (s_maxy[start:end, None] > uy0[None, :])
            )
            cand_unk_hit[start:end] = np.any(ov, axis=1)
    else:
        cand_unk_hit = np.ones(n, dtype=bool) if unk_bounds.shape[0] > 0 else np.zeros(n, dtype=bool)

    if use_fast and fully_observed_rect:
        cand_out_obs = (
            (wx + b_minx < grid_minx - 1e-6)
            | (wx + b_maxx > grid_maxx + 1e-6)
            | (wy + b_miny < grid_miny - 1e-6)
            | (wy + b_maxy > grid_maxy + 1e-6)
        )
    else:
        cand_out_obs = np.ones(n, dtype=bool)

    # Precompute point-to-nearest-obstacle lower bound for exact clearance caching without checking far obstacles
    if obs_bounds.shape[0] > 0 and evidence.obstacle_tree is not None:
        pts = np.array([Point(float(xi), float(yi)) for xi, yi in zip(wx, wy)], dtype=object)
        nearest_idx = evidence.obstacle_tree.nearest(pts)
        # Note: shapely.distance on nearest obs point gives fast upper bound to nearest vertex; only obstacles
        # whose bbox is within (nearest_pt_dist + 2*r_nom_circ) can possibly be nearest to nominal_union!
        nearest_pt_dists = np.array(
            [pts[i].distance(obs_polys[int(nearest_idx[i])]) for i in range(n)], dtype=np.float64
        )
    else:
        nearest_pt_dists = np.full(n, 999.0, dtype=np.float64)

    margin = float(profile.horizontal_clearance_margin_m)
    rot_cache: dict[float, SpacecraftPoseGeometry] = {round(float(nom_theta_deg) % 360.0, 2): base_tpl}

    def _get_translated_geom(xi: float, yi: float, thi: float) -> SpacecraftPoseGeometry:
        if zero_rot_variance:
            tpl = base_tpl
        else:
            key = round(thi % 360.0, 2)
            tpl = rot_cache.get(key)
            if tpl is None:
                tpl = build_spacecraft_geometry(profile, 0.0, 0.0, key)
                if len(rot_cache) < 720:
                    rot_cache[key] = tpl
        return SpacecraftPoseGeometry(
            x_m=xi,
            y_m=yi,
            theta_deg=thi,
            body_polygon_m=affinity.translate(tpl.body_polygon_m, xoff=xi, yoff=yi),
            foot_polygons_m=tuple(
                (fid, affinity.translate(fp, xoff=xi, yoff=yi)) for fid, fp in tpl.foot_polygons_m
            ),
            nominal_union_m=affinity.translate(tpl.nominal_union_m, xoff=xi, yoff=yi),
            buffered_envelope_m=affinity.translate(tpl.buffered_envelope_m, xoff=xi, yoff=yi),
        )

    for i in range(n):
        xi = float(wx[i])
        yi = float(wy[i])
        thi = float(wtheta[i])
        need_geom = bool(cand_obs_hit[i] or cand_unk_hit[i] or cand_out_obs[i] or (not zero_rot_variance) or force_naive_exact)

        geom: SpacecraftPoseGeometry | None = _get_translated_geom(xi, yi, thi) if need_geom else None

        # 1. Observed containment check
        if cand_out_obs[i]:
            assert geom is not None
            if evidence.observed_region_poly_m.is_empty:
                out_obs[i] = True
            elif float(geom.buffered_envelope_m.difference(evidence.observed_region_poly_m).area) > CONTACT_DISTANCE_TOL_M:
                out_obs[i] = True

        # 2. Unknown exposure check (exact disjoint STRtree)
        if cand_unk_hit[i] and evidence.unknown_tree is not None and unk_polys:
            assert geom is not None
            u_hits = evidence.unknown_tree.query(geom.buffered_envelope_m)
            u_area = 0.0
            for uidx in u_hits:
                up = unk_polys[int(uidx)]
                if geom.buffered_envelope_m.intersects(up):
                    u_area += float(geom.buffered_envelope_m.intersection(up).area)
            u_frac = u_area / max(1e-9, float(geom.buffered_envelope_m.area))
            if u_frac > profile.max_unknown_exposure_fraction + CONTACT_DISTANCE_TOL_M:
                unk_inter[i] = True

        # 3. Exact mapped obstacle & clearance check
        if obs_polys and evidence.obstacle_tree is not None:
            if not cand_obs_hit[i] and not force_naive_exact:
                # Provably no overlap with buffered_envelope_m; compute exact nominal_clearance over tight candidate bbox
                assert zero_rot_variance
                search_r = float(nearest_pt_dists[i]) + r_nom_circ + 0.5
                q_box = box(xi - search_r, yi - search_r, xi + search_r, yi + search_r)
                hit_indices = evidence.obstacle_tree.query(q_box)
                if len(hit_indices) == 0:
                    clearances[i] = round(max(0.0, float(nearest_pt_dists[i]) - r_nom_circ), 4)
                else:
                    nom_world = affinity.translate(base_tpl.nominal_union_m, xoff=xi, yoff=yi)
                    min_d = 999.0
                    for oidx in hit_indices:
                        d_nom = float(nom_world.distance(obs_polys[int(oidx)]))
                        if d_nom < min_d:
                            min_d = d_nom
                    clearances[i] = round(min_d, 4)
                    if min_d < margin - CONTACT_DISTANCE_TOL_M:
                        clear_viol[i] = True
            else:
                assert geom is not None
                hits = evidence.obstacle_tree.query(geom.buffered_envelope_m)
                for oidx in hits:
                    op = obs_polys[int(oidx)]
                    if _pose_intersects_poly(geom.body_polygon_m, op):
                        body_col[i] = True
                    for _, fp in geom.foot_polygons_m:
                        if _pose_intersects_poly(fp, op):
                            foot_col[i] = True
                    if _pose_intersects_poly(geom.buffered_envelope_m, op):
                        clear_viol[i] = True

                # Exact nominal clearance
                search_r = float(nearest_pt_dists[i]) + r_nom_circ + margin + 0.5
                near_indices = evidence.obstacle_tree.query(box(xi - search_r, yi - search_r, xi + search_r, yi + search_r))
                min_d = 999.0
                for oidx in near_indices:
                    d_nom = float(geom.nominal_union_m.distance(obs_polys[int(oidx)]))
                    if d_nom < min_d:
                        min_d = d_nom
                if len(near_indices) == 0:
                    min_d = round(max(0.0, float(nearest_pt_dists[i]) - r_nom_circ), 4)
                clearances[i] = round(min_d, 4)
                if min_d < margin - CONTACT_DISTANCE_TOL_M:
                    clear_viol[i] = True

        # 4. Separate DEM slope & roughness tracking (reported alongside H & U, without mutating H definition)
        if evaluate_terrain_per_sample and evidence.terrain_available:
            cell = evidence.grid.projected_to_cell(xi, yi)
            if cell is not None:
                cc_i, rr_i = cell
                # Check tight bounding DEM check around center; full polygon check only if borderline
                if evidence.terrain_valid_mask[rr_i, cc_i]:
                    s_c = float(evidence.slope_deg[rr_i, cc_i])
                    r_c = float(evidence.roughness_m[rr_i, cc_i]) if np.isfinite(evidence.roughness_m[rr_i, cc_i]) else 0.0
                    if abs(s_c - profile.max_slope_deg) <= 2.5 or (
                        profile.max_roughness_m is not None and abs(r_c - profile.max_roughness_m) <= 0.35
                    ):
                        t_geom = geom if geom is not None else _get_translated_geom(xi, yi, thi)
                        ts = sample_footprint_terrain_stats(t_geom.nominal_union_m, evidence)
                        if ts.slope_max_deg is not None and ts.slope_max_deg > profile.max_slope_deg:
                            slp_exc[i] = True
                        if (
                            profile.max_roughness_m is not None
                            and ts.roughness_max_m is not None
                            and ts.roughness_max_m > profile.max_roughness_m
                        ):
                            rgh_exc[i] = True
                    else:
                        if math.isfinite(s_c) and s_c > profile.max_slope_deg:
                            slp_exc[i] = True
                        if profile.max_roughness_m is not None and math.isfinite(r_c) and r_c > profile.max_roughness_m:
                            rgh_exc[i] = True

        h_val = bool(body_col[i] or foot_col[i] or clear_viol[i])
        u_val = bool(unk_inter[i] or out_obs[i])
        event_h[i] = h_val
        event_u[i] = u_val

        flags: list[str] = []
        if body_col[i]:
            flags.append("body_collision")
        if foot_col[i]:
            flags.append("foot_collision")
        if clear_viol[i]:
            flags.append("clearance_violation")
        if unk_inter[i]:
            flags.append("unknown_intersection")
        if out_obs[i]:
            flags.append("outside_observed")
        if slp_exc[i]:
            flags.append("slope_exceeded")
        if rgh_exc[i]:
            flags.append("roughness_exceeded")
        cause_list.append(tuple(flags))

    return ExactTouchdownArrayResult(
        x_m=wx,
        y_m=wy,
        theta_deg=wtheta,
        event_h=event_h,
        event_u=event_u,
        body_collision=body_col,
        foot_collision=foot_col,
        clearance_violation=clear_viol,
        unknown_intersection=unk_inter,
        outside_observed=out_obs,
        slope_exceeded=slp_exc,
        roughness_exceeded=rgh_exc,
        nominal_clearance_m=clearances,
        cause_flags_per_sample=tuple(cause_list),
    )
