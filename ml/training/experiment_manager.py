"""Experiment run management: run directories, configs, fingerprints, checkpoints, comparisons."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from ml.training.stage02a_audit import REPO_ROOT


class ExperimentManager:
    """Manages reproducible experiment runs under runs/stage02b/."""

    def __init__(self, runs_root: Path | None = None) -> None:
        self.runs_root = runs_root or (REPO_ROOT / "runs/stage02b")

    def create_run_dir(self, experiment_id: str, model_name: str, run_tag: str = "") -> Path:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        suffix = f"_{run_tag}" if run_tag else ""
        run_dir = self.runs_root / f"{experiment_id}_{model_name}_{ts}{suffix}"
        (run_dir / "checkpoints").mkdir(parents=True, exist_ok=True)
        (run_dir / "logs").mkdir(parents=True, exist_ok=True)
        return run_dir

    def save_run_metadata(
        self,
        run_dir: Path,
        config: dict[str, Any],
        dataset_fingerprint: str | None,
        model_version: str,
        eval_fingerprint: str | None = None,
    ) -> Path:
        meta = {
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "experiment_id": config.get("experiment_id"),
            "model_version": model_version,
            "dataset_fingerprint": dataset_fingerprint,
            "evaluation_fingerprint": eval_fingerprint or dataset_fingerprint,
            "seed": config.get("seed", 42),
            "checkpoint_dir": str(run_dir / "checkpoints"),
        }
        if config.get("source_experiment") is not None:
            meta["source_experiment"] = config["source_experiment"]
        if config.get("source_checkpoint_sha256") is not None:
            meta["source_checkpoint_sha256"] = config["source_checkpoint_sha256"]
        if config.get("weights_source") is not None and config.get("source_checkpoint_sha256") is not None:
            meta["weights_source"] = config["weights_source"]
        (run_dir / "resolved_config.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
        meta_path = run_dir / "run_metadata.json"
        meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        return meta_path

    def record_metrics(self, run_dir: Path, metrics: dict[str, Any]) -> Path:
        m_path = run_dir / "metrics.json"
        m_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
        return m_path

    def record_checkpoint_manifest(
        self,
        run_dir: Path,
        best_ckpt: str | None = None,
        last_ckpt: str | None = None,
        epoch: int = 0,
        best_epoch: int | None = None,
        configured_epochs: int | None = None,
    ) -> Path:
        payload: dict[str, Any] = {"best": best_ckpt, "last": last_ckpt, "epoch": int(epoch)}
        if best_epoch is not None:
            payload["best_epoch"] = int(best_epoch)
        if configured_epochs is not None:
            payload["configured_epochs"] = int(configured_epochs)
        ckpt_path = run_dir / "checkpoints/checkpoint_manifest.json"
        ckpt_path.write_text(
            json.dumps(payload, indent=2) + "\n",
            encoding="utf-8",
        )
        return ckpt_path

    def compare_runs(self, run_dirs: list[Path]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for rd in run_dirs:
            meta_p = rd / "run_metadata.json"
            met_p = rd / "metrics.json"
            meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}
            met = json.loads(met_p.read_text(encoding="utf-8")) if met_p.is_file() else {}
            rows.append({
                "run_dir": rd.name,
                "experiment_id": meta.get("experiment_id"),
                "model_version": meta.get("model_version"),
                "dataset_fingerprint": meta.get("dataset_fingerprint"),
                "mAP50": met.get("summary", {}).get("mAP50"),
                "mAP50_95": met.get("summary", {}).get("mAP50_95"),
                "f1_50": met.get("summary", {}).get("f1_50"),
            })
        return rows
