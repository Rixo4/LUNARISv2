"""LUNARIS V3.1 Stage 03G Unified Scientific Integration package."""
from science.integration.cache import (
    CancelledExecutionError,
    CancellationToken,
    ExecutionState,
    ExecutionStatusRecord,
    UnifiedScienceCache,
)
from science.integration.capabilities import ALLOWED_CAPABILITY_STATUSES, CapabilityStatus, discover_capabilities
from science.integration.configuration import ALLOWED_EXECUTION_MODES, AnalysisRequest, ExecutionMode
from science.integration.contracts import (
    StrictContractError,
    assert_no_earth_crs,
    build_evidence_dashboard_summary,
    dump_strict_json,
    pydantic_schema_compatibility_specs,
    sanitize_strict_json,
)
from science.integration.engine import AnalysisSession, LunarisScienceEngine
from science.integration.manifest import MANIFEST_SCHEMA_VERSION, build_unified_analysis_manifest
from science.integration.provenance import build_provenance_bundle, collect_software_versions

__all__ = [
    "ALLOWED_CAPABILITY_STATUSES",
    "ALLOWED_EXECUTION_MODES",
    "MANIFEST_SCHEMA_VERSION",
    "AnalysisRequest",
    "AnalysisSession",
    "CapabilityStatus",
    "CancellationToken",
    "CancelledExecutionError",
    "ExecutionMode",
    "ExecutionState",
    "ExecutionStatusRecord",
    "LunarisScienceEngine",
    "StrictContractError",
    "UnifiedScienceCache",
    "assert_no_earth_crs",
    "build_evidence_dashboard_summary",
    "build_provenance_bundle",
    "build_unified_analysis_manifest",
    "collect_software_versions",
    "discover_capabilities",
    "dump_strict_json",
    "pydantic_schema_compatibility_specs",
    "sanitize_strict_json",
]
