"""Comparative scientific metrics contracts for fair paired evaluation (Task 16)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class BaselineMethodOutcome:
    """Complete comparative evaluation of one selection method on identical domain & shared offsets."""

    method_id: str
    method_label: str
    candidate_domain_size: int
    positions_examined: int
    poses_examined: int
    nominal_accepted_positions: int
    nominal_retained_fraction: float
    retained_area_m2: float | None
    abstained: bool
    abstention_reason: str | None
    selected_pose_xy_theta: tuple[float, float, float] | None
    selected_pose_px: tuple[float, float] | None
    exact_nominal_violation: bool | None
    false_acceptance_against_mapped: int
    independent_false_low_hazard_rate: float | None
    independent_reference_note: str
    p_h: float | None
    p_u: float | None
    p_h_or_u: float | None
    p_h_and_u: float | None
    exposure_summary: dict[str, Any] | None
    search_runtime_ms: float
    method_disclosures: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["method_disclosures"] = list(self.method_disclosures)
        return d
