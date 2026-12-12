"""Stereo dependency discovery, viewing geometry eligibility & output DEM verification (Tasks 08–09)."""
from __future__ import annotations

import os
import platform
import shutil
from typing import Any

from science.reconstruction.contracts import StereoDEMContract, StereoPairInput


def detect_stereo_stack() -> dict[str, Any]:
    """Inspect runtime binaries/libs for optional NASA ASP / USGS ISIS / SPICE stereo pipeline."""
    stereo_bin = shutil.which("stereo") or shutil.which("parallel_stereo")
    isis_root = os.environ.get("ISISROOT") or ""
    isis_bin = shutil.which("spiceinit") or (bool(isis_root) and os.path.isdir(isis_root))
    try:
        import spiceypy  # type: ignore  # noqa: F401
        spice_ok = True
    except Exception:
        spice_ok = False
    linux_worker_url = os.environ.get("LUNARIS_STEREO_WORKER_URL") or None
    ready = bool(stereo_bin and (isis_bin or linux_worker_url) and spice_ok)

    return {
        "os_platform": platform.system(),
        "asp_available": bool(stereo_bin),
        "asp_binary": stereo_bin,
        "isis_available": bool(isis_bin),
        "spice_available": spice_ok,
        "remote_linux_worker_configured": bool(linux_worker_url),
        "ready": ready,
        "status": "AVAILABLE" if ready else "UNSUPPORTED_PREREQUISITES",
        "disclaimer": (
            "External NASA ASP / USGS ISIS / SPICE stereo worker available."
            if ready
            else "ASP / ISIS / SPICE dependencies unavailable in current host environment; never claims real ASP DEM reconstruction."
        ),
    }


def assess_stereo_pair_eligibility(
    pair: StereoPairInput,
    *,
    stack_probe: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Check whether a pair satisfies calibrated lunar stereo requirements before any worker dispatch."""
    probe = stack_probe or detect_stereo_stack()
    reasons: list[str] = []

    if pair.same_nac_left_right_strip or (
        pair.left_orbit_id is not None and pair.right_orbit_id is not None and pair.left_orbit_id == pair.right_orbit_id
    ):
        reasons.append("SAME_OBSERVATION_NAC_PAIR_NOT_ELIGIBLE: L/R strips from one NAC observation do not constitute a calibrated stereo pair.")
    if pair.convergence_angle_deg is None or not (5.0 <= float(pair.convergence_angle_deg) <= 45.0):
        reasons.append("CONVERGENCE_ANGLE_OUT_OF_RANGE: Requires stereo convergence angle inside [5.0, 45.0] degrees.")
    if pair.solar_incidence_diff_deg is not None and float(pair.solar_incidence_diff_deg) > 25.0:
        reasons.append("ILLUMINATION_INCOMPATIBLE: Solar incidence difference exceeds 25.0 deg threshold.")
    if pair.overlap_fraction is None or float(pair.overlap_fraction) < 0.15:
        reasons.append("INSUFFICIENT_OVERLAP: Requires verified ground overlap >= 0.15.")
    if not pair.isis_calibrated or not pair.spice_kernels_available:
        reasons.append("MISSING_CALIBRATION_SPICE_METADATA: Requires ISIS radiometric calibration and SPICE kernels.")
    if not probe.get("ready"):
        reasons.append("STEREO_STACK_UNAVAILABLE: NASA ASP / USGS ISIS / SPICE worker unavailable.")

    return {
        "left_image_id": pair.left_image_id,
        "right_image_id": pair.right_image_id,
        "eligible": len(reasons) == 0,
        "status": "ELIGIBLE" if len(reasons) == 0 else "UNAVAILABLE",
        "rejection_reasons": reasons,
        "stack_probe": probe,
    }


def validate_stereo_dem_output(contract: StereoDEMContract) -> dict[str, Any]:
    """Validate stereo DEM output contract strictly blocking unverified RMSE or real-ASP claims."""
    errors: list[str] = []
    warnings: list[str] = []

    if not contract.output_dem_hash:
        errors.append("MISSING_OUTPUT_DEM_HASH")
    if contract.native_gsd_m <= 0.0:
        errors.append("INVALID_NATIVE_GSD")
    if not (0.0 <= contract.valid_coverage_fraction <= 1.0):
        errors.append("INVALID_COVERAGE_FRACTION")
    if not (0.0 <= contract.completeness_fraction <= 1.0):
        errors.append("INVALID_COMPLETENESS_FRACTION")
    if contract.rmse_vs_reference_m is not None and not contract.reference_comparison_performed:
        errors.append("RMSE_FABRICATION_BLOCKED: rmse_vs_reference_m cannot be reported without reference_comparison_performed=True.")
    if not contract.reference_comparison_performed:
        warnings.append("Independent terrain reference comparison not performed; RMSE unavailable (null).")
    if contract.is_synthetic:
        warnings.append("SYNTHETIC_CONTRACT_VALIDATION_ONLY: NOT a real NASA ASP reconstructed lunar DEM.")

    return {
        "valid": len(errors) == 0,
        "status": "SYNTHETIC_CONTRACT_VALIDATED" if (len(errors) == 0 and contract.is_synthetic) else ("VALIDATED" if len(errors) == 0 else "REJECTED"),
        "errors": errors,
        "warnings": warnings,
        "contract": contract.to_dict(),
    }
