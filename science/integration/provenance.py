"""Software environment & scientific provenance collectors (Task 07)."""
from __future__ import annotations

import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import scipy
import shapely


def collect_software_versions() -> dict[str, str]:
    """Capture actual loaded scientific Python runtime versions."""
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "numpy": str(np.__version__),
        "scipy": str(scipy.__version__),
        "shapely": str(shapely.__version__),
    }


def build_provenance_bundle(
    *,
    source_sha256: str,
    dem_sha256: str | None,
    coverage_sha256: str | None,
    checkpoint_sha256: str,
    config_hash: str,
    revision_id: str,
    catalogue_digest: str,
    eval_fingerprint_sha256: str | None,
    stage_runtimes_ms: dict[str, float],
    created_utc: str | None = None,
) -> dict[str, Any]:
    """Build complete provenance metadata block for manifests & export bundles."""
    return {
        "generated_utc": created_utc or datetime.now(timezone.utc).isoformat(),
        "source_sha256": source_sha256,
        "dem_sha256": dem_sha256,
        "coverage_sha256": coverage_sha256,
        "checkpoint_sha256": checkpoint_sha256,
        "config_hash": config_hash,
        "detection_revision_id": revision_id,
        "catalogue_digest": catalogue_digest,
        "eval_fingerprint_sha256": eval_fingerprint_sha256,
        "software_versions": collect_software_versions(),
        "processing_durations_ms": {k: round(float(v), 3) for k, v in stage_runtimes_ms.items()},
    }
