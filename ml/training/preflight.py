"""Stage 02B safety gate: enforces READY_FOR_STAGE_02B and dataset approval before training."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from ml.training.readiness import evaluate_training_readiness, validate_experiment_configs
from ml.training.stage02a_audit import REPO_ROOT, read_json


def run_preflight(
    experiment_id: str,
    repo_root: Path = REPO_ROOT,
    run_audits: bool = False,
) -> dict[str, Any]:
    """Verify Stage 02B training preflight gate. Never bypasses G0 or readiness."""
    exp_map = {
        "EXP-A": "ml/configs/experiment_a.yaml",
        "EXP-B": "ml/configs/experiment_b.yaml",
        "EXP-C": "ml/configs/experiment_c.yaml",
    }
    if experiment_id not in exp_map:
        raise ValueError(f"Unknown experiment_id: {experiment_id}. Expected {sorted(exp_map)}")

    readiness = evaluate_training_readiness(repo_root=repo_root, run_audits=run_audits)
    cfg_check = validate_experiment_configs(repo_root=repo_root)

    exp_cfg = yaml.safe_load((repo_root / exp_map[experiment_id]).read_text(encoding="utf-8"))
    ds_cfg = yaml.safe_load((repo_root / exp_cfg["dataset_yaml"]).read_text(encoding="utf-8"))

    # Check latest decision for every evaluation tile: must be explicitly 'approved'
    # (blocks rejected, correction_requested, unresolved, and pending)
    review_dir = repo_root / "scientific_data/manifests/review"
    prog_path = review_dir / "review_progress.json"
    review_prog = read_json(prog_path) if prog_path.is_file() else {}
    by_qt = review_prog.get("by_queue_type", {})
    if "evaluation_val_test" in by_qt:
        eval_prog = by_qt["evaluation_val_test"]
    else:
        ev_v = by_qt.get("evaluation_val", {})
        ev_t = by_qt.get("evaluation_test", {})
        eval_prog = {
            k: int(ev_v.get(k, 0)) + int(ev_t.get(k, 0))
            for k in ("total", "approved", "rejected", "correction_requested", "unresolved", "pending")
        }
    eval_total = int(eval_prog.get("total", 0))
    eval_approved = int(eval_prog.get("approved", 0))
    eval_rejected = int(eval_prog.get("rejected", 0))
    eval_corr = int(eval_prog.get("correction_requested", 0))
    eval_unres = int(eval_prog.get("unresolved", 0))
    eval_pending = int(eval_prog.get("pending", 0))
    unapproved_eval = eval_total - eval_approved

    issues: list[str] = []
    if readiness.get("status") != "READY_FOR_STAGE_02B":
        issues.append(f"Readiness gate is {readiness.get('status')} (requires READY_FOR_STAGE_02B)")
    if not cfg_check.get("passed"):
        issues.extend(cfg_check.get("issues", ["Experiment config validation failed"]))
    if ds_cfg.get("nc") != 1 or ds_cfg.get("names", {}).get(0) != "boulder":
        issues.append("Dataset YAML must specify single class 0: boulder")
    if eval_total == 0 or unapproved_eval > 0 or eval_rejected > 0:
        issues.append(
            f"Evaluation queue requires 100% approved ({eval_approved}/{eval_total} approved; "
            f"rejected={eval_rejected}, correction_requested={eval_corr}, "
            f"unresolved={eval_unres}, pending={eval_pending})"
        )

    return {
        "experiment_id": experiment_id,
        "readiness_status": readiness.get("status"),
        "passed": len(issues) == 0,
        "issues": issues,
        "blockers": readiness.get("blockers", []),
        "experiment_config": exp_cfg,
        "dataset_config": ds_cfg,
    }


def require_ready_for_training(experiment_id: str, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Hard enforcement barrier: raises RuntimeError if Stage 02B training is not unlocked."""
    res = run_preflight(experiment_id=experiment_id, repo_root=repo_root, run_audits=False)
    if not res["passed"]:
        raise RuntimeError(f"TRAINING_LOCKED ({experiment_id}): " + "; ".join(res["issues"]))
    return res
