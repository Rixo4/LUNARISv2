"""LUNARIS Discovery Mode: AI-assisted lunar image localization & manual registration."""
from __future__ import annotations

from science.localization.pipeline import LunarLocalizationPipeline, compute_manual_registration
from science.localization.reference_index import LunarReferenceIndex, build_default_reference_index

__all__ = [
    "LunarLocalizationPipeline",
    "LunarReferenceIndex",
    "build_default_reference_index",
    "compute_manual_registration",
]
