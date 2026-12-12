"""Evaluation engine with strict test-set isolation during model selection/tuning."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ml.training.metrics import (
    compute_map,
    stratify_by_boulder_size,
    stratify_by_geographic_group,
)


class EvaluationEngine:
    """Computes segmentation metrics, confusion matrices, and stratified reports."""

    def evaluate(
        self,
        predictions: list[dict[str, Any]],
        ground_truths: list[dict[str, Any]],
        split: str = "val",
        tuning_mode: bool = True,
        frozen_model: bool = False,
        out_path: Path | None = None,
    ) -> dict[str, Any]:
        """Evaluate predictions against ground truth.

        Split policy:
        - 'val' is used for model selection and hyperparameter tuning.
        - 'test' is permitted ONLY for final frozen-model evaluation (tuning_mode=False, frozen_model=True).
        """
        if split not in ("val", "test"):
            raise ValueError(f"Evaluation split must be 'val' or 'test', got '{split}'.")
        if split == "test" and (tuning_mode or not frozen_model):
            raise ValueError(
                "Held-out test split is isolated: permitted only for final frozen-model evaluation "
                "(requires tuning_mode=False and frozen_model=True)."
            )

        summary = compute_map(predictions, ground_truths)
        by_size = stratify_by_boulder_size(predictions, ground_truths)
        by_group = stratify_by_geographic_group(predictions, ground_truths)

        report = {
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "split": split,
            "tuning_mode": tuning_mode,
            "gt_instances": len(ground_truths),
            "pred_instances": len(predictions),
            "summary": summary,
            "by_boulder_size": by_size,
            "by_geographic_group": by_group,
        }
        if out_path is not None:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report
