"""Model registry and Ultralytics compatibility checks (no weight downloads)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ModelSpec:
    name: str
    role: str
    framework: str
    task: str
    config_ref: str
    weights_filename: str
    license_note: str


MODEL_REGISTRY: dict[str, ModelSpec] = {
    "yolo26s-seg": ModelSpec(
        name="yolo26s-seg",
        role="primary_candidate",
        framework="ultralytics",
        task="segment",
        config_ref="yolo26s-seg.yaml",
        weights_filename="yolo26s-seg.pt",
        license_note="AGPL-3.0 (Ultralytics open-source path per TECHNICAL_LOCK.md)",
    ),
    "yolo11s-seg": ModelSpec(
        name="yolo11s-seg",
        role="comparison_candidate",
        framework="ultralytics",
        task="segment",
        config_ref="yolo11s-seg.yaml",
        weights_filename="yolo11s-seg.pt",
        license_note="AGPL-3.0 (Ultralytics open-source path per TECHNICAL_LOCK.md)",
    ),
    "bouldernet_mask_rcnn": ModelSpec(
        name="bouldernet_mask_rcnn",
        role="research_comparator",
        framework="detectron2_optional",
        task="segment",
        config_ref="bouldernet_mask_rcnn.yaml",
        weights_filename="bouldernet_mask_rcnn.pth",
        license_note="CC-BY-4.0 / Zenodo 8171052",
    ),
}


def get_model_spec(model_name: str) -> ModelSpec:
    if model_name not in MODEL_REGISTRY:
        raise ValueError(f"Unsupported model candidate: {model_name}. Expected one of {sorted(MODEL_REGISTRY)}")
    return MODEL_REGISTRY[model_name]


def check_ultralytics_compatibility(model_name: str = "yolo26s-seg") -> dict[str, Any]:
    """Verify Ultralytics compatibility for YOLO models without downloading weights.

    Separate non-Ultralytics backends (such as bouldernet_mask_rcnn) return compatible=False
    until a dedicated backend adapter is implemented and verified.
    """
    spec = get_model_spec(model_name)
    if spec.framework != "ultralytics":
        return {
            "model": spec.name,
            "role": spec.role,
            "framework": spec.framework,
            "task": spec.task,
            "ultralytics_version": None,
            "default_task_supported": False,
            "backend_adapter_implemented": False,
            "weights_downloaded": False,
            "compatible": False,
            "note": f"{spec.name} uses separate backend '{spec.framework}' and requires its own adapter.",
        }

    import os
    import tempfile

    os.environ.setdefault("YOLO_CONFIG_DIR", tempfile.gettempdir())
    import ultralytics
    from ultralytics import YOLO

    model = YOLO(spec.config_ref, task=spec.task)
    arch_ok = model.task == "segment" and hasattr(model, "model")
    return {
        "model": spec.name,
        "role": spec.role,
        "framework": spec.framework,
        "task": spec.task,
        "config_yaml": str(getattr(model, "yaml_file", None) or spec.config_ref),
        "model_class": type(model.model).__name__,
        "ultralytics_version": getattr(ultralytics, "__version__", "unknown"),
        "default_task_supported": arch_ok,
        "backend_adapter_implemented": True,
        "weights_downloaded": False,
        "compatible": arch_ok,
    }
