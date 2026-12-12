"""Generate Stage 02A hardware, preflight, and readiness reports."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ml.training.experiment_runner import load_experiment_registry
from ml.training.colab_preflight import evaluate_track_readiness, run_preflight
from ml.training.smoke_test import run_e00_smoke_test
from ml.utils.env import collect_hardware_report, get_repo_root


def generate_stage02a_reports(
    *,
    repo_root: Path | None = None,
    run_smoke: bool = False,
    stage01_tests_passed: bool | None = None,
    stage02a_tests_passed: bool | None = None,
) -> dict[str, Any]:
    root = repo_root or get_repo_root()
    reports_dir = root / "ml" / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    hw_report = collect_hardware_report(root)
    (reports_dir / "hardware_report.json").write_text(json.dumps(hw_report, indent=2), encoding="utf-8")

    preflight_e01 = run_preflight("E01", repo_root=root)
    track_readiness = evaluate_track_readiness(root)
    preflight_e01["track_readiness"] = track_readiness
    (reports_dir / "training_preflight.json").write_text(json.dumps(preflight_e01, indent=2), encoding="utf-8")

    smoke_res = run_e00_smoke_test(root) if run_smoke else None

    registry = load_experiment_registry(root)
    exp_manifest_path = root / "scientific_data" / "manifests" / "experiment_dataset_manifest.json"
    exp_manifest = json.loads(exp_manifest_path.read_text(encoding="utf-8")) if exp_manifest_path.is_file() else {}
    analytics_path = root / "scientific_data" / "manifests" / "lunar_analytics.json"
    analytics = json.loads(analytics_path.read_text(encoding="utf-8")) if analytics_path.is_file() else {}

    # Determine overall Stage 02A readiness status strictly from observed gates:
    # READY_FOR_TRAINING | GPU_ENVIRONMENT_REQUIRED | SCIENTIFIC_REVIEW_REQUIRED | DEPENDENCY_BLOCKED | PREFLIGHT_FAILED
    status = preflight_e01["status"]
    blockers = list(preflight_e01.get("blockers", []))
    if not hw_report.get("gpu", {}).get("cuda_gpu_available", False):
        gpu_note = "Local workstation has no NVIDIA CUDA GPU; Google Colab GPU required for E01-E07."
        if gpu_note not in blockers:
            blockers.append(gpu_note)

    manual_split_path = root / "scientific_data" / "prepared" / "lunar_manual_v1" / "split_report.json"
    mixed_split_path = root / "scientific_data" / "prepared" / "lunar_mixed_v1" / "split_report.json"
    eval_split_path = root / "scientific_data" / "prepared" / "shared_evaluation_v1" / "split_report.json"
    manual_split = json.loads(manual_split_path.read_text(encoding="utf-8")) if manual_split_path.is_file() else {}
    mixed_split = json.loads(mixed_split_path.read_text(encoding="utf-8")) if mixed_split_path.is_file() else {}
    eval_split = json.loads(eval_split_path.read_text(encoding="utf-8")) if eval_split_path.is_file() else {}

    readiness = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "stage": "02A",
        "readiness_status": status,
        "track_readiness": track_readiness,
        "hardware_target_recommendation": hw_report["training_recommendation"]["target"],
        "g0_status": preflight_e01["g0_check"],
        "candidate_dataset_stats": {
            "clean_lunar_tiles": analytics.get("lunar_images_clean"),
            "valid_polygons": analytics.get("lunar_boulder_annotations_clean"),
            "median_gsd_m_per_px": analytics.get("gsd_m_per_px_across_tiles", {}).get("median"),
            "median_bbox_max_dim_px": analytics.get("bbox_max_dim_px", {}).get("median"),
            "max_instances_per_tile": analytics.get("instances_per_image", {}).get("max"),
        },
        "approved_dataset_stats": {
            "approved_for_evaluation": exp_manifest.get("shared_evaluation", {}).get("approved_for_evaluation", False),
            "approved_train_tiles": manual_split.get("tile_counts", {}).get("train", 0),
            "approved_val_tiles": eval_split.get("tile_counts", {}).get("val", manual_split.get("tile_counts", {}).get("val", 0)),
            "approved_test_tiles": eval_split.get("tile_counts", {}).get("test", manual_split.get("tile_counts", {}).get("test", 0)),
            "lunar_manual_v1": manual_split.get("tile_counts", {}),
            "lunar_mixed_v1": mixed_split.get("tile_counts", {}),
            "shared_evaluation_v1": eval_split.get("tile_counts", {}),
        },
        "experiment_registry_ids": sorted(registry.get("experiments", {}).keys()),
        "colab_notebook": "COLAB_READY/LUNARIS_TRAINING.ipynb",
        "smoke_test_e00": smoke_res,
        "tests": {
            "stage01_passed": stage01_tests_passed,
            "stage02a_passed": stage02a_tests_passed,
        },
        "blockers": blockers,
        "recommended_e01_command": (
            "python -m ml.training.train --exp E01 --device 0"
            if hw_report.get("gpu", {}).get("cuda_gpu_available", False)
            else "Run ml/notebooks/LUNARIS_Stage02_Training.ipynb on Google Colab GPU (after G0 sign-off): python -m ml.training.train --exp E01 --device 0"
        ),
    }
    (reports_dir / "stage02a_readiness.json").write_text(json.dumps(readiness, indent=2), encoding="utf-8")
    return readiness


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Stage 02A reports")
    parser.add_argument("--run-smoke", action="store_true")
    parser.add_argument("--stage01-passed", action="store_true")
    parser.add_argument("--stage02a-passed", action="store_true")
    args = parser.parse_args()
    res = generate_stage02a_reports(
        run_smoke=args.run_smoke,
        stage01_tests_passed=args.stage01_passed,
        stage02a_tests_passed=args.stage02a_passed,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
