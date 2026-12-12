"""Immutable versioned mission scenario registry contracts & duplication (Task 14)."""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from science.mission.candidate_generation import CandidateSearchConfig
from science.mission.contracts import LandingScreeningMode
from science.mission.evidence import MissionEvidenceBundle
from science.mission.profiles import SpacecraftProfile
from science.mission.simulation.contracts import SimulationStageMode, TouchdownDistributionSpec


@dataclass(frozen=True)
class MissionScenarioRecord:
    """Immutable versioned mission configuration snapshot pinned to exact scientific evidence."""

    scenario_id: str
    label: str
    dataset_id: str | None
    analysis_id: str | None
    revision_id: str
    checkpoint_sha256: str | None
    inference_profile: str
    hazard_version: int
    evidence_digest: str
    profile: dict[str, Any]
    distribution: dict[str, Any]
    search_settings: dict[str, Any]
    screening_mode: LandingScreeningMode
    stage_mode: SimulationStageMode
    scenario_digest: str
    parent_scenario_id: str | None = None
    notes: str = ""
    scientific_limitations: tuple[str, ...] = ()
    created_utc: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["scientific_limitations"] = list(self.scientific_limitations)
        return d


def build_scenario_record(
    *,
    label: str,
    dataset_id: str | None,
    evidence: MissionEvidenceBundle,
    profile: SpacecraftProfile,
    distribution: TouchdownDistributionSpec,
    search_cfg: CandidateSearchConfig,
    screening_mode: LandingScreeningMode = "strict_scientific",
    stage_mode: SimulationStageMode = "two_stage",
    scenario_id: str | None = None,
    parent_scenario_id: str | None = None,
    notes: str = "",
) -> MissionScenarioRecord:
    prof_d = profile.to_dict()
    dist_d = distribution.to_dict()
    srch_d = asdict(search_cfg)
    payload = {
        "dataset_id": dataset_id,
        "analysis_id": evidence.analysis_id,
        "revision_id": evidence.revision_id,
        "checkpoint_sha256": evidence.checkpoint_sha256,
        "inference_profile": evidence.inference_profile,
        "hazard_version": evidence.hazard_version,
        "evidence_digest": evidence.evidence_digest,
        "profile_digest": profile.canonical_digest(),
        "distribution_digest": distribution.canonical_digest(),
        "search_settings": srch_d,
        "screening_mode": screening_mode,
        "stage_mode": stage_mode,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:24]
    limitations: list[str] = []
    if not evidence.g1_validated:
        limitations.append("G1=NOT_PASSED provisional fallback detector active.")
    if not evidence.height_available:
        limitations.append("Individual boulder heights unavailable (null); 2D horizontal exclusion only.")
    if not evidence.terrain_available:
        limitations.append("DEM/slope unavailable (boulder-only mode).")

    return MissionScenarioRecord(
        scenario_id=scenario_id or f"scen_{uuid.uuid4().hex[:12]}",
        label=label,
        dataset_id=dataset_id,
        analysis_id=evidence.analysis_id,
        revision_id=evidence.revision_id,
        checkpoint_sha256=evidence.checkpoint_sha256,
        inference_profile=evidence.inference_profile,
        hazard_version=evidence.hazard_version,
        evidence_digest=evidence.evidence_digest,
        profile=prof_d,
        distribution=dist_d,
        search_settings=srch_d,
        screening_mode=screening_mode,
        stage_mode=stage_mode,
        scenario_digest=digest,
        parent_scenario_id=parent_scenario_id,
        notes=notes,
        scientific_limitations=tuple(limitations),
        created_utc=datetime.now(timezone.utc).isoformat(),
    )


def duplicate_scenario_with_changes(
    parent: MissionScenarioRecord,
    *,
    label: str,
    evidence: MissionEvidenceBundle,
    profile: SpacecraftProfile,
    distribution: TouchdownDistributionSpec,
    search_cfg: CandidateSearchConfig,
    screening_mode: LandingScreeningMode | None = None,
    stage_mode: SimulationStageMode | None = None,
    notes: str = "",
) -> MissionScenarioRecord:
    return build_scenario_record(
        label=label,
        dataset_id=parent.dataset_id,
        evidence=evidence,
        profile=profile,
        distribution=distribution,
        search_cfg=search_cfg,
        screening_mode=screening_mode or parent.screening_mode,
        stage_mode=stage_mode or parent.stage_mode,
        parent_scenario_id=parent.scenario_id,
        notes=notes or f"Duplicated from {parent.scenario_id}",
    )


def check_scenario_compatibility(scenarios: list[MissionScenarioRecord]) -> tuple[bool, list[str]]:
    """Detect incompatible datasets, revisions, hazard versions, or terrain regimes across scenarios."""
    if len(scenarios) <= 1:
        return True, []
    warnings: list[str] = []
    ref = scenarios[0]
    for s in scenarios[1:]:
        if s.dataset_id != ref.dataset_id or s.analysis_id != ref.analysis_id:
            warnings.append(
                f"INCOMPATIBLE_REGION_OR_ANALYSIS: Scenario '{s.label}' ({s.analysis_id}) differs from '{ref.label}' ({ref.analysis_id})."
            )
        if s.revision_id != ref.revision_id:
            warnings.append(
                f"REVISION_MISMATCH: Scenario '{s.label}' uses revision '{s.revision_id}' vs '{ref.revision_id}'."
            )
        if s.hazard_version != ref.hazard_version:
            warnings.append(
                f"HAZARD_VERSION_MISMATCH: Scenario '{s.label}' uses h{s.hazard_version} vs h{ref.hazard_version}."
            )
        if s.checkpoint_sha256 != ref.checkpoint_sha256:
            warnings.append(
                f"CHECKPOINT_MISMATCH: Scenario '{s.label}' checkpoint differs from '{ref.label}'."
            )
        ref_t = ref.profile.get("require_terrain_evidence", True)
        cur_t = s.profile.get("require_terrain_evidence", True)
        if bool(ref_t) != bool(cur_t):
            warnings.append(
                f"TERRAIN_MODE_MISMATCH: Cannot equate boulder-only ({cur_t}) with full-terrain ({ref_t}) requirements."
            )
    return (len(warnings) == 0), warnings
