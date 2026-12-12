"""CLI entry point for LUNARIS Stage 02 training and E00 smoke test."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ml.training.experiment_runner import run_experiment
from ml.training.colab_preflight import run_preflight


def main() -> None:
    parser = argparse.ArgumentParser(description="LUNARIS Stage 02 training CLI")
    parser.add_argument("--exp", default="E01", help="Experiment ID (E00-E07)")
    parser.add_argument("--data", type=Path, default=None, help="Optional dataset data.yaml override")
    parser.add_argument("--device", default=None, help="Device override (e.g. '0', 'cpu')")
    parser.add_argument("--epochs", type=int, default=None, help="Optional epoch count override")
    parser.add_argument("--batch", type=float, default=None, help="Optional batch size override")
    parser.add_argument("--imgsz", type=int, default=None, help="Optional image size override")
    parser.add_argument("--resume", action="store_true", help="Resume from last.pt if present")
    parser.add_argument("--preflight-only", action="store_true", help="Run preflight checks without launching training")
    parser.add_argument("--allow-cpu-training", action="store_true", help="Explicitly allow CPU training (testing only)")
    parser.add_argument("--weights-dir", type=Path, default=None, help="Optional local cache directory for .pt weights")
    args = parser.parse_args()

    if args.preflight_only:
        rep = run_preflight(args.exp, allow_cpu_training=args.allow_cpu_training)
        print(json.dumps(rep, indent=2))
        return

    batch_val = int(args.batch) if args.batch is not None and args.batch.is_integer() else args.batch
    res = run_experiment(
        args.exp,
        data_yaml_override=args.data,
        device=args.device,
        resume=args.resume,
        epochs_override=args.epochs,
        batch_override=batch_val,
        imgsz_override=args.imgsz,
        allow_cpu_training=args.allow_cpu_training,
        weights_dir=args.weights_dir,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
