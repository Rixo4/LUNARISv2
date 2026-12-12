"""Seeded Ordinary Monte Carlo (PCG64) & optional scrambled Sobol QMC samplers (Tasks 03 & 04)."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np
from scipy.stats import norm, qmc

from science.mission.simulation.contracts import (
    SIMULATION_ENGINE_VERSION,
    SampleBatchMetadata,
    TouchdownDistributionSpec,
)
from science.mission.simulation.distributions import transform_standard_normal_variates

# Locked canonical sample budgets
MC_SCREENING_SAMPLES = 1000
MC_FINALIST_SAMPLES = 10000
SOBOL_SCREENING_SAMPLES = 1024
SOBOL_FINALIST_SAMPLES = 8192


@dataclass(frozen=True)
class TouchdownSampleBatch:
    """Reusable sampled standard normal & transformed displacement arrays for fair paired evaluation."""

    metadata: SampleBatchMetadata
    z_xy: np.ndarray  # float64 (N, 2)
    z_theta: np.ndarray  # float64 (N,)
    dx_m: np.ndarray  # float64 (N,)
    dy_m: np.ndarray  # float64 (N,)
    dtheta_deg: np.ndarray  # float64 (N,)
    scramble_batches_xy_theta: tuple[tuple[np.ndarray, np.ndarray, np.ndarray], ...] = ()


def _array_sha256(*arrays: np.ndarray) -> str:
    h = hashlib.sha256()
    for arr in arrays:
        q = np.round(np.asarray(arr, dtype=np.float64), 8)
        h.update(q.tobytes())
    return h.hexdigest()[:24]


def generate_touchdown_samples(
    dist: TouchdownDistributionSpec,
    *,
    sample_count_override: int | None = None,
    seed_override: int | None = None,
) -> TouchdownSampleBatch:
    """Generate seeded IID PCG64 Monte Carlo or power-of-two scrambled Sobol QMC touchdown samples."""
    n = int(sample_count_override if sample_count_override is not None else dist.sample_count)
    seed = int(seed_override if seed_override is not None else dist.seed)

    if n < 1 or n > 50000:
        raise ValueError(f"sample_count out of bounds [1, 50000]: {n}")

    if dist.sampling_method == "monte_carlo":
        rng = np.random.Generator(np.random.PCG64(seed))
        z_all = rng.standard_normal((n, 3), dtype=np.float64)
        z_xy = z_all[:, :2]
        z_theta = z_all[:, 2]
        dx_m, dy_m, dtheta_deg = transform_standard_normal_variates(z_xy, z_theta, dist)
        meta = SampleBatchMetadata(
            sampling_method="monte_carlo",
            seed=seed,
            generator="numpy.PCG64",
            sample_count=n,
            sample_array_digest=_array_sha256(dx_m, dy_m, dtheta_deg),
            standard_normal_digest=_array_sha256(z_xy, z_theta),
            simulation_version=SIMULATION_ENGINE_VERSION,
            scramble_replicate_count=None,
        )
        return TouchdownSampleBatch(
            metadata=meta,
            z_xy=z_xy,
            z_theta=z_theta,
            dx_m=dx_m,
            dy_m=dy_m,
            dtheta_deg=dtheta_deg,
        )

    # Scrambled Sobol quasi-Monte Carlo (power-of-two n strictly enforced)
    if (n & (n - 1)) != 0:
        raise ValueError(f"Sobol QMC requires exact power-of-two sample_count, got {n}.")
    m_pow = int(round(np.log2(n)))
    eps = 1e-12

    sobol_primary = qmc.Sobol(d=3, scramble=True, seed=seed)
    u_primary = np.clip(sobol_primary.random_base2(m=m_pow), eps, 1.0 - eps)
    z_primary = norm.ppf(u_primary)
    z_xy = z_primary[:, :2]
    z_theta = z_primary[:, 2]
    dx_m, dy_m, dtheta_deg = transform_standard_normal_variates(z_xy, z_theta, dist)

    # Independent scrambles for numerical variability assessment (Task 04 & Task 08)
    reps: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = [(dx_m, dy_m, dtheta_deg)]
    for rep_idx in range(1, dist.sobol_scramble_replicates):
        sob_r = qmc.Sobol(d=3, scramble=True, seed=seed + rep_idx * 1009)
        u_r = np.clip(sob_r.random_base2(m=m_pow), eps, 1.0 - eps)
        z_r = norm.ppf(u_r)
        rx, ry, rth = transform_standard_normal_variates(z_r[:, :2], z_r[:, 2], dist)
        reps.append((rx, ry, rth))

    meta = SampleBatchMetadata(
        sampling_method="sobol",
        seed=seed,
        generator="scipy.stats.qmc.Sobol(scramble=True)",
        sample_count=n,
        sample_array_digest=_array_sha256(dx_m, dy_m, dtheta_deg),
        standard_normal_digest=_array_sha256(z_xy, z_theta),
        simulation_version=SIMULATION_ENGINE_VERSION,
        scramble_replicate_count=len(reps),
    )
    return TouchdownSampleBatch(
        metadata=meta,
        z_xy=z_xy,
        z_theta=z_theta,
        dx_m=dx_m,
        dy_m=dy_m,
        dtheta_deg=dtheta_deg,
        scramble_batches_xy_theta=tuple(reps),
    )
