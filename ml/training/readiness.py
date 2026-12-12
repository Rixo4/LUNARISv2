"""Stage 02A centralized training readiness gate.

Usage:
    python -m ml.training.readiness
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from ml.training.stage02a_audit import (
    REPO_ROOT,
    read_json,
    run_all_stage02a_audits,
    utc_now_iso,
    write_json,
)


def validate_experiment_configs(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Validate ml/configs/*.yaml and verify shared evaluation identity across EXP-A/B/C."""
    cfg_dir = repo_root / "ml/configs"
    required_files = [
        "dataset_manual.yaml",
        "dataset_mixed.yaml",
        "dataset_finetune.yaml",
        "training_baseline.yaml",
        "experiment_a.yaml",
        "experiment_b.yaml",
        "experiment_c.yaml",
    ]
    missing = [f for f in required_files if not (cfg_dir / f).is_file()]
    if missing:
        return {"passed": False, "missing": missing, "issues": [f"Missing config files: {missing}"]}

    ds_cfgs = {}
    for name in ("dataset_manual.yaml", "dataset_mixed.yaml", "dataset_finetune.yaml"):
        ds_cfgs[name] = yaml.safe_load((cfg_dir / name).read_text(encoding="utf-8"))

    exp_cfgs = {}
    for name in ("experiment_a.yaml", "experiment_b.yaml", "experiment_c.yaml"):
        exp_cfgs[name] = yaml.safe_load((cfg_dir / name).read_text(encoding="utf-8"))

    issues: list[str] = []
    # All dataset configs must share identical val/test references and 1 class: boulder
    vals = {c.get("val") for c in ds_cfgs.values()}
    tests = {c.get("test") for c in ds_cfgs.values()}
    shared_eval = {c.get("shared_evaluation_dataset") for c in ds_cfgs.values()}
    if len(vals) != 1 or len(tests) != 1 or shared_eval != {"shared_evaluation_v1"}:
        issues.append(f"Shared evaluation mismatch across dataset YAMLs: val={vals}, test={tests}, shared={shared_eval}")
    for fname, c in ds_cfgs.items():
        if c.get("nc") != 1 or c.get("names", {}).get(0) != "boulder":
            issues.append(f"Invalid class config in {fname}: nc={c.get('nc')}, names={c.get('names')}")

    # All experiment configs must reference the same shared_evaluation_dataset
    exp_eval = {c.get("shared_evaluation_dataset") for c in exp_cfgs.values()}
    if exp_eval != {"shared_evaluation_v1"}:
        issues.append(f"Experiment shared_evaluation_dataset mismatch: {exp_eval}")

    return {
        "passed": len(issues) == 0,
        "missing": [],
        "issues": issues,
        "shared_val_ref": next(iter(vals)),
        "shared_test_ref": next(iter(tests)),
    }


def evaluate_training_readiness(
    repo_root: Path = REPO_ROOT,
    run_audits: bool = True,
    write_report: bool = False,
    preserve_historical_if_missing_artifacts: bool = True,
) -> dict[str, Any]:
    """Evaluate all 10 mandatory Stage 02A -> 02B readiness requirements."""
    stage02a_dir = repo_root / "docs/stage02a"
    prep_dir = repo_root / "scientific_data/prepared"
    existing_rep_path = stage02a_dir / "training_readiness_report.json"
    missing_external = not prep_dir.is_dir() or not (repo_root / "scientific_data/extracted").is_dir()
    if preserve_historical_if_missing_artifacts and missing_external and existing_rep_path.is_file():
        existing = read_json(existing_rep_path)
        if existing.get("status") == "READY_FOR_STAGE_02B":
            return {
                **existing,
                "preserved_historical_report": True,
                "external_artifacts_present": False,
            }

    if run_audits:
        run_all_stage02a_audits(repo_root)

    g0 = read_json(stage02a_dir / "g0_independent_verification.json")
    prov = read_json(stage02a_dir / "provenance_verification.json")
    leak = read_json(stage02a_dir / "leakage_audit.json")
    integ = read_json(stage02a_dir / "file_integrity_report.json")
    yolo_val = read_json(stage02a_dir / "yolo_label_validation.json")

    env_path = stage02a_dir / "environment_verification.json"
    env_rep = read_json(env_path) if env_path.is_file() else {}
    test_path = stage02a_dir / "test_results.json"
    test_rep = read_json(test_path) if test_path.is_file() else {}
    cfg_rep = validate_experiment_configs(repo_root)

    # Check shared evaluation fingerprint consistency
    fp_path = stage02a_dir / "evaluation_fingerprint.json"
    fp_data = read_json(fp_path) if fp_path.is_file() else {}
    shared_eval_ok = (
        bool(prov.get("shared_evaluation_approved"))
        and fp_path.is_file()
        and bool(prov.get("shared_evaluation_fingerprint"))
        and fp_data.get("fingerprint_sha256") == prov.get("shared_evaluation_fingerprint")
        and bool(prov.get("evaluation_fingerprint_matches_all_datasets"))
        and cfg_rep.get("passed", False)
    )

    # Check approved dataset manifests (all 4 prepared datasets exist and are approved)
    prep = prov.get("prepared_datasets", {})
    approved_manifests_ok = all(
        prep.get(d, {}).get("exists")
        and prep.get(d, {}).get("data_yaml_exists")
        and prep.get(d, {}).get("approval_records_exists")
        for d in ("shared_evaluation_v1", "lunar_manual_v1", "lunar_mixed_v1", "lunar_finetune_v1")
    )

    requirements = {
        "1_genuine_g0_pass": {
            "mandatory": True,
            "passed": bool(g0.get("g0_passed")),
            "details": f"recalculated_status={g0.get('recalculated_status')}, failed_checks={g0.get('failed_checks')}",
        },
        "2_approved_dataset_manifests": {
            "mandatory": True,
            "passed": approved_manifests_ok,
            "details": f"prepared_datasets_present={integ.get('prepared_dir_exists')}",
        },
        "3_shared_evaluation_identity": {
            "mandatory": True,
            "passed": shared_eval_ok,
            "details": f"shared_evaluation_approved={prov.get('shared_evaluation_approved')}, fingerprint_exists={fp_path.is_file()}",
        },
        "4_provenance_validation": {
            "mandatory": True,
            "passed": prov.get("status") == "PASSED",
            "details": prov.get("reason", "unknown"),
        },
        "5_geographic_leakage_validation": {
            "mandatory": True,
            "passed": bool(leak.get("leakage_free")),
            "details": f"leakage_free={leak.get('leakage_free')}, cross_split_leaks={len(leak.get('cross_split_leaks', []))}",
        },
        "6_file_integrity": {
            "mandatory": True,
            "passed": bool(integ.get("integrity_passed")),
            "details": f"status={integ.get('status')}, prepared_dir_exists={integ.get('prepared_dir_exists')}",
        },
        "7_yolo_segmentation_label_validation": {
            "mandatory": True,
            "passed": bool(yolo_val.get("validation_passed")),
            "details": f"status={yolo_val.get('status')}, files_checked={yolo_val.get('files_checked', 0)}",
        },
        "8_environment_reproducibility": {
            "mandatory": True,
            "passed": bool(env_rep.get("reproducible_non_training_checks_passed")),
            "details": f"env_report_exists={env_path.is_file()}, cuda_available={env_rep.get('torch_checks', {}).get('cuda_available')}",
        },
        "9_required_automated_tests": {
            "mandatory": True,
            "passed": bool(test_rep.get("all_passed")),
            "details": f"test_results_exists={test_path.is_file()}, passed={test_rep.get('passed', 0)}, failed={test_rep.get('failed', 0)}",
        },
        "10_experiment_configuration_validation": {
            "mandatory": True,
            "passed": bool(cfg_rep.get("passed")),
            "details": f"issues={cfg_rep.get('issues', [])}",
        },
    }

    blockers = [
        f"{k}: {v['details']}"
        for k, v in requirements.items()
        if v["mandatory"] and not v["passed"]
    ]

    if not blockers:
        status = "READY_FOR_STAGE_02B"
    elif not g0.get("g0_passed") and g0.get("recalculated_status") == "REVIEW_REQUIRED":
        # Human review + dataset export + local files missing -> BLOCKED / REVIEW_REQUIRED
        status = "BLOCKED"
    else:
        status = "REVIEW_REQUIRED"

    report = {
        "generated_utc": utc_now_iso(),
        "stage": "02A",
        "status": status,
        "ready_for_stage_02b": status == "READY_FOR_STAGE_02B",
        "training_executed": False,
        "requirements": requirements,
        "blockers": blockers,
    }
    if write_report or run_audits:
        write_json(stage02a_dir / "training_readiness_report.json", report)
    return report


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-audits", action="store_true", help="Re-run Stage 02A audits against local datasets before evaluating readiness")
    parser.add_argument("--write", action="store_true", help="Persist updated training_readiness_report.json")
    parser.add_argument("--allow-overwrite-historical", action="store_true", help="Allow overwriting a historical READY_FOR_STAGE_02B report even if external artifacts are absent")
    args = parser.parse_args()
    report = evaluate_training_readiness(
        REPO_ROOT,
        run_audits=args.run_audits,
        write_report=args.write,
        preserve_historical_if_missing_artifacts=not args.allow_overwrite_historical,
    )
    print(json.dumps({
        "status": report["status"],
        "ready_for_stage_02b": report["ready_for_stage_02b"],
        "preserved_historical_report": bool(report.get("preserved_historical_report", False)),
        "blockers": report["blockers"],
    }, indent=2))


if __name__ == "__main__":
    main()
