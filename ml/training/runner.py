"""CLI runner for LUNARIS Stage 02B training pipeline (dry-run / safety-gated)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ml.training.engine import TrainingConfig, TrainingEngine
from ml.training.stage02a_audit import REPO_ROOT


def validate_split_policy(
    eval_split: str,
    tuning: bool,
    frozen_model: bool,
    mode: str = "train",
    execute: bool = False,
) -> None:
    """Enforce split policy: train on train, select on val, test only on final frozen-model eval."""
    if mode == "train" and eval_split == "test":
        raise ValueError(
            "Split policy violation: '--eval-split test' is prohibited in the training command; "
            "use '--mode eval --eval-split test --frozen-model' for final frozen-model evaluation."
        )
    if eval_split == "test" and (tuning or not frozen_model):
        raise ValueError(
            "Split policy violation: 'test' evaluation is permitted only as final frozen-model "
            "evaluation (--frozen-model without --tuning)."
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", choices=["EXP-A", "EXP-B", "EXP-C"], default="EXP-A")
    parser.add_argument("--model", choices=["yolo26s-seg", "yolo11s-seg"], default="yolo26s-seg")
    parser.add_argument("--mode", choices=["train", "eval"], default="train")
    parser.add_argument("--eval-split", choices=["val", "test"], default="val")
    parser.add_argument("--tuning", action="store_true", help="Model selection / tuning mode (val only)")
    parser.add_argument("--frozen-model", action="store_true", help="Final frozen-model evaluation")
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument("--execute", action="store_true", help="Attempt live training or frozen eval (requires READY_FOR_STAGE_02B)")
    parser.add_argument("--checkpoint", type=Path, default=None, help="Frozen checkpoint path for --mode eval")
    parser.add_argument("--weights", type=Path, default=None, help="Optional local pretrained weights path (no downloads)")
    parser.add_argument("--batch", type=int, default=None, help="Override batch size (default 4 for 8GB VRAM)")
    parser.add_argument("--epochs", type=int, default=None, help="Override epoch count (e.g. for controlled smoke run)")
    parser.add_argument("--max-det", type=int, default=None, help="Optional validator max_det override")
    parser.add_argument("--conf", type=float, default=None, help="Optional validator confidence threshold override")
    parser.add_argument("--iou", type=float, default=None, help="Optional validator IoU threshold override")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    validate_split_policy(
        args.eval_split,
        tuning=args.tuning,
        frozen_model=args.frozen_model,
        mode=args.mode,
        execute=args.execute,
    )

    exp_file = {
        "EXP-A": REPO_ROOT / "ml/configs/experiment_a.yaml",
        "EXP-B": REPO_ROOT / "ml/configs/experiment_b.yaml",
        "EXP-C": REPO_ROOT / "ml/configs/experiment_c.yaml",
    }[args.experiment]
    baseline_file = REPO_ROOT / "ml/configs/training_baseline.yaml"

    cfg = TrainingConfig.from_yaml_files(exp_file, baseline_file)
    cfg.model_candidate = args.model
    if args.weights is not None:
        cfg.weights_path = str(args.weights)
    if args.batch is not None:
        cfg.batch = args.batch
    if args.epochs is not None:
        cfg.epochs = args.epochs
    engine = TrainingEngine(repo_root=REPO_ROOT)

    if args.mode == "eval" and args.execute:
        if args.checkpoint is None:
            raise ValueError("--checkpoint is required for '--mode eval --execute'.")
        res = engine.evaluate_frozen_model(
            cfg,
            args.checkpoint,
            eval_split=args.eval_split,
            max_det=args.max_det,
            conf=args.conf,
            iou=args.iou,
        )
    elif args.execute:
        res = engine.execute_training(cfg, dry_run=False)
    else:
        res = engine.execute_training(cfg, dry_run=True)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
