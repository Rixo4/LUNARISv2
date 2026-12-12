"""Stage 02 training preflight checks and G0 scientific gate enforcement.

Verifies:
1. Hardware & GPU/CUDA readiness (never silently launches full-scale CPU training).
2. G0 readiness report (`scientific_data/manifests/g0_readiness_report.json`).
3. Approved dataset export presence (`data.yaml`, `approval_records.json`, `split_report.json`).
4. Geographic split independence (`leakage_free`, `coldspots_in_eval_splits == 0`).
5. Experiment configuration validity (`E00`-`E07`).
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from ml.utils.env import collect_hardware_report, get_repo_root


REQUIRED_PACKAGES = (
    "torch",
    "torchvision",
    "ultralytics",
    "sahi",
    "opencv-python",
    "numpy",
    "scipy",
    "shapely",
    "pillow",
    "pandas",
    "pyyaml",
    "matplotlib",
    "scikit-learn",
    "scikit-image",
    "tensorboard",
    "pytest",
    "psutil",
)


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _manual_core_checks_ok(g0: dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify non-coldspot G0 integrity checks required for manual-only experiments."""
    checks = g0.get("checks")
    if not isinstance(checks, dict):
        # Minimal/fixture reports without per-check breakdown fall back to g0_passed.
        return bool(g0.get("g0_passed", False)), []

    required_manual_keys = (
        "1_lunar_source_verification",
        "2_dataset_license_verification",
        "3_geographic_split_independence",
        "4_manual_training_representation",
        "7_resolution_of_invalid_or_quarantined_inputs",
    )
    failures = [k for k in required_manual_keys if not bool(checks.get(k, False))]
    return len(failures) == 0, [f"Manual core G0 check failed: {k}" for k in failures]


def verify_g0_gate(
    repo_root: Path | None = None,
    dataset_key: str | None = None,
) -> dict[str, Any]:
    """Evaluate overall G0 gate and experiment-specific dataset approval.

    - Manual-only datasets (``EXP-A``, ``shared_evaluation_v1``) require manual core
      checks, independent human review of shared ``val``/``test``, leakage-free splits,
      and verified dataset exports, without requiring cold-spot quality review.
    - Mixed-provenance datasets (``EXP-B``, ``EXP-C``) additionally require full
      G0 passage including cold-spot quality review sign-off.
    """
    root = repo_root or get_repo_root()
    manifests_dir = root / "scientific_data" / "manifests"
    g0_path = manifests_dir / "g0_readiness_report.json"
    exp_manifest_path = manifests_dir / "experiment_dataset_manifest.json"
    split_v2_path = manifests_dir / "split_validation_report_v2.json"

    if not g0_path.is_file():
        return {
            "g0_passed": False,
            "gate": "PREFLIGHT_FAILED",
            "approved_for_scientific_training": False,
            "blockers": [f"Missing G0 report: {g0_path.as_posix()}"],
        }

    g0 = _load_json(g0_path)
    exp_man = _load_json(exp_manifest_path) if exp_manifest_path.is_file() else {}
    split_v2 = _load_json(split_v2_path) if split_v2_path.is_file() else {}

    track = "mixed_provenance" if dataset_key in ("EXP-B", "EXP-C") else (
        "manual_only" if dataset_key in ("EXP-A", "shared_evaluation_v1") else "synthetic_smoke"
    )

    blockers: list[str] = []
    leakage_free = bool(split_v2.get("leakage_free", False))
    coldspots_in_eval = int(split_v2.get("coldspots_in_eval_splits", 1))
    if not leakage_free or coldspots_in_eval != 0:
        blockers.append("Geographic split independence violated (leakage_free=False or coldspots in eval).")

    shared_eval = exp_man.get("shared_evaluation", {})
    shared_eval_approved = bool(shared_eval.get("approved_for_evaluation", False))
    if dataset_key != "synthetic_smoke" and not shared_eval_approved:
        blockers.append(
            f"Independent human evaluation review pending: "
            f"val {shared_eval.get('val_independently_reviewed_tiles', 0)}/{shared_eval.get('val_clean_tiles', 44)}, "
            f"test {shared_eval.get('test_independently_reviewed_tiles', 0)}/{shared_eval.get('test_clean_tiles', 54)}."
        )

    dataset_approved = False
    dataset_export_exists = False
    dataset_name = None

    if dataset_key in ("EXP-A", "EXP-B", "EXP-C"):
        ds_info = exp_man.get("experiments", {}).get(dataset_key, {})
        dataset_name = ds_info.get("name")
        dataset_approved = bool(ds_info.get("approved_for_training", False))
    elif dataset_key == "shared_evaluation_v1":
        dataset_name = "shared_evaluation_v1"
        dataset_approved = shared_eval_approved
    elif dataset_key == "synthetic_smoke":
        dataset_name = "synthetic_smoke"
        dataset_approved = True

    if dataset_name and dataset_name != "synthetic_smoke":
        # EXP-C uses EXP-B (lunar_mixed_v1) + EXP-A (lunar_manual_v1)
        if dataset_key == "EXP-C":
            p_mixed = root / "scientific_data" / "prepared" / "lunar_mixed_v1"
            p_manual = root / "scientific_data" / "prepared" / "lunar_manual_v1"
            dataset_export_exists = (
                (p_mixed / "data.yaml").is_file()
                and (p_mixed / "approval_records.json").is_file()
                and (p_manual / "data.yaml").is_file()
                and (p_manual / "approval_records.json").is_file()
            )
            if not dataset_export_exists:
                blockers.append("Approved exports missing for EXP-C (requires lunar_mixed_v1 and lunar_manual_v1).")
        else:
            prep_dir = root / "scientific_data" / "prepared" / dataset_name
            dataset_export_exists = (prep_dir / "data.yaml").is_file() and (prep_dir / "approval_records.json").is_file()
            if not dataset_export_exists:
                blockers.append(f"Approved export missing for {dataset_name}: {prep_dir.as_posix()}")

    g0_passed = bool(g0.get("g0_passed", False)) and leakage_free and coldspots_in_eval == 0
    manual_core_ok, manual_core_blockers = _manual_core_checks_ok(g0)

    if track == "manual_only":
        if not manual_core_ok:
            blockers.extend(manual_core_blockers)
        if not dataset_approved:
            blockers.append(f"Manual-only dataset {dataset_key} is not approved_for_training/evaluation.")
        passed = manual_core_ok and leakage_free and coldspots_in_eval == 0 and shared_eval_approved and dataset_approved and dataset_export_exists
    elif track == "mixed_provenance":
        blockers.extend(g0.get("unresolved_blockers", []))
        if not dataset_approved:
            blockers.append(f"Mixed-provenance dataset {dataset_key} is not approved_for_training.")
        passed = g0_passed and shared_eval_approved and dataset_approved and dataset_export_exists
    else:
        passed = g0_passed

    # Deduplicate blockers preserving order
    seen: set[str] = set()
    unique_blockers = []
    for b in blockers:
        if b not in seen:
            seen.add(b)
            unique_blockers.append(b)

    return {
        "g0_passed": bool(g0.get("g0_passed", False)),
        "track": track,
        "dataset_key": dataset_key,
        "dataset_name": dataset_name,
        "dataset_approved": dataset_approved,
        "dataset_export_exists": dataset_export_exists,
        "leakage_free": leakage_free,
        "coldspots_in_eval_splits": coldspots_in_eval,
        "manual_core_checks_ok": manual_core_ok,
        "approved_for_scientific_training": passed,
        "gate": "G0_PASSED" if g0.get("g0_passed", False) else g0.get("gate", "REVIEW_REQUIRED"),
        "blockers": unique_blockers,
        "shared_evaluation_approved": shared_eval_approved,
    }


def evaluate_track_readiness(repo_root: Path | None = None) -> dict[str, Any]:
    """Evaluate separate readiness for manual-only vs mixed-provenance tracks."""
    root = repo_root or get_repo_root()
    hw = collect_hardware_report(root)
    has_gpu = bool(hw.get("gpu", {}).get("cuda_gpu_available", False))

    manual_gate = verify_g0_gate(root, dataset_key="EXP-A")
    eval_gate = verify_g0_gate(root, dataset_key="shared_evaluation_v1")
    mixed_gate = verify_g0_gate(root, dataset_key="EXP-B")

    def _track_status(gate_res: dict[str, Any]) -> str:
        if not gate_res["approved_for_scientific_training"]:
            return "SCIENTIFIC_REVIEW_REQUIRED"
        if not has_gpu:
            return "GPU_ENVIRONMENT_REQUIRED"
        return "READY_FOR_TRAINING"

    return {
        "manual_only": {
            "status": _track_status(manual_gate),
            "scientific_gate_passed": manual_gate["approved_for_scientific_training"],
            "shared_evaluation_ready": eval_gate["approved_for_scientific_training"],
            "experiments": ["E01", "E02", "E05", "E06", "E08", "E10", "E11"],
            "dataset": "EXP-A (lunar_manual_v1) + shared_evaluation_v1",
            "blockers": manual_gate["blockers"] + ([] if has_gpu else ["Google Colab CUDA GPU required for training."]),
        },
        "mixed_provenance": {
            "status": _track_status(mixed_gate),
            "scientific_gate_passed": mixed_gate["approved_for_scientific_training"],
            "overall_g0_passed": mixed_gate["g0_passed"],
            "experiments": ["E03", "E04"],
            "dataset": "EXP-B (lunar_mixed_v1) / EXP-C (lunar_finetune_v1)",
            "blockers": mixed_gate["blockers"] + ([] if has_gpu else ["Google Colab CUDA GPU required for training."]),
        },
    }


def run_preflight(
    experiment_id: str = "E01",
    *,
    repo_root: Path | None = None,
    allow_cpu_smoke: bool = False,
    allow_cpu_training: bool = False,
) -> dict[str, Any]:
    """Run full preflight validation for a target experiment (E00-E07)."""
    root = repo_root or get_repo_root()
    hw = collect_hardware_report(root)
    reg_path = root / "ml" / "configs" / "experiments" / "experiment_registry.json"
    if not reg_path.is_file():
        return {
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "experiment_id": experiment_id,
            "status": "PREFLIGHT_FAILED",
            "can_launch_training": False,
            "blockers": [f"Missing experiment registry: {reg_path.as_posix()}"],
        }

    registry = _load_json(reg_path)
    exp_entry = registry.get("experiments", {}).get(experiment_id)
    if not exp_entry:
        return {
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "experiment_id": experiment_id,
            "status": "PREFLIGHT_FAILED",
            "can_launch_training": False,
            "blockers": [f"Unknown experiment_id: {experiment_id}"],
        }

    exp_cfg_path = root / exp_entry["config_path"]
    exp_cfg = _load_yaml(exp_cfg_path)
    requires_g0 = bool(exp_cfg.get("requires_g0", True))
    dataset_key = exp_cfg.get("dataset_key")

    pkg_versions = hw.get("ml_packages", {})
    missing_pkgs = [p for p in REQUIRED_PACKAGES if not pkg_versions.get(p)]
    g0_check = verify_g0_gate(root, dataset_key=dataset_key)
    has_gpu = bool(hw.get("gpu", {}).get("cuda_gpu_available", False))

    blockers: list[str] = []
    if missing_pkgs:
        blockers.append(f"Missing required ML dependencies: {', '.join(missing_pkgs)}")
    if requires_g0 and not g0_check["approved_for_scientific_training"]:
        blockers.extend(g0_check["blockers"])
    if not has_gpu and requires_g0 and not allow_cpu_training:
        blockers.append(
            "No local CUDA GPU detected; full-scale CPU training is blocked. Use Google Colab GPU or pass explicit override only for testing."
        )
    if not has_gpu and not requires_g0 and not allow_cpu_smoke and not exp_cfg.get("allow_synthetic_when_g0_blocked", False):
        blockers.append("No CUDA GPU detected for non-synthetic run.")

    if missing_pkgs:
        status = "DEPENDENCY_BLOCKED"
    elif requires_g0 and not g0_check["approved_for_scientific_training"]:
        status = "SCIENTIFIC_REVIEW_REQUIRED"
    elif not has_gpu and requires_g0 and not allow_cpu_training:
        status = "GPU_ENVIRONMENT_REQUIRED"
    elif blockers:
        status = "PREFLIGHT_FAILED"
    else:
        status = "READY_FOR_TRAINING"

    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "experiment_id": experiment_id,
        "experiment_name": exp_cfg.get("name"),
        "requires_g0": requires_g0,
        "status": status,
        "can_launch_training": status == "READY_FOR_TRAINING",
        "missing_packages": missing_pkgs,
        "g0_check": g0_check,
        "hardware_summary": {
            "cpu": hw.get("cpu", {}).get("name"),
            "ram_gb": hw.get("ram_gb"),
            "disk_free_gb": hw.get("disk", {}).get("free_gb"),
            "cuda_gpu_available": has_gpu,
            "gpu_model": hw.get("gpu", {}).get("gpu_model"),
            "vram_gb": hw.get("gpu", {}).get("vram_gb"),
            "recommended_target": hw.get("training_recommendation", {}).get("target"),
        },
        "blockers": blockers,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="LUNARIS Stage 02 training preflight check")
    parser.add_argument("--exp", default="E01", help="Experiment ID (E00-E07)")
    parser.add_argument("--out", type=Path, default=Path("ml/reports/training_preflight.json"))
    args = parser.parse_args()
    report = run_preflight(args.exp)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
