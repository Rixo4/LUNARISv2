"""Unified Stage 06G mission provenance record builder (Task 13)."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from science.mission.comparison.pipeline import COMPARISON_ENGINE_VERSION
from science.mission.landing import MISSION_ENGINE_VERSION
from science.mission.rover.pipeline import ROVER_ENGINE_VERSION
from science.mission.simulation.contracts import SIMULATION_ENGINE_VERSION

ADVANCED_ENGINE_VERSION = "06FG-v1"


def build_unified_mission_provenance(
    *,
    dataset_id: str | None,
    dataset_hash: str | None,
    analysis_id: str | None,
    model_id: str,
    checkpoint_sha256: str | None,
    inference_profile: str,
    revision_id: str,
    hazard_version: int,
    evidence_digest: str,
    terrain_gsd_m: float | None,
    mission_profile: dict[str, Any] | None = None,
    mission_requirements: dict[str, Any] | None = None,
    search_configuration: dict[str, Any] | None = None,
    simulation_distribution: dict[str, Any] | None = None,
    sample_metadata: dict[str, Any] | None = None,
    scientific_limitations: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    """Assemble immutable mission provenance linking dataset, detector, revision, terrain & mission params."""
    prov = {
        "dataset_id": dataset_id,
        "dataset_hash": dataset_hash,
        "analysis_id": analysis_id,
        "model_id": model_id,
        "checkpoint_sha256": checkpoint_sha256,
        "inference_profile": inference_profile,
        "revision_id": revision_id,
        "hazard_version": int(hazard_version),
        "evidence_digest": evidence_digest,
        "terrain_gsd_m": terrain_gsd_m,
        "mission_geometry": mission_profile,
        "mission_requirements": mission_requirements,
        "search_configuration": search_configuration,
        "simulation_distribution": simulation_distribution,
        "sample_metadata": sample_metadata,
        "algorithm_versions": {
            "landing_engine": MISSION_ENGINE_VERSION,
            "rover_engine": ROVER_ENGINE_VERSION,
            "simulation_engine": SIMULATION_ENGINE_VERSION,
            "comparison_engine": COMPARISON_ENGINE_VERSION,
            "advanced_mission_engine": ADVANCED_ENGINE_VERSION,
        },
        "scientific_limitations": list(scientific_limitations),
        "is_flight_certified": False,
        "recorded_utc": datetime.now(timezone.utc).isoformat(),
    }
    prov["provenance_sha256"] = hashlib.sha256(
        json.dumps(prov, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return prov
