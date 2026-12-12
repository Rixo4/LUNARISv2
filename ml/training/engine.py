"""Modular training engine for LUNARIS Stage 02B (EXP-A, EXP-B, EXP-C)."""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import torch
import yaml

from ml.training.experiment_manager import ExperimentManager
from ml.training.model_registry import check_ultralytics_compatibility, get_model_spec
from ml.training.preflight import require_ready_for_training, run_preflight
from ml.training.stage02a_audit import REPO_ROOT


@dataclass
class TrainingConfig:
    experiment_id: str
    model_candidate: str = "yolo26s-seg"
    imgsz: int = 512
    batch: int | str = 4
    optimizer: str = "auto"
    lr0: float | None = None
    epochs: int = 100
    patience: int = 20
    seed: int = 42
    deterministic: bool = True
    amp: bool = True
    cache: bool = False
    workers: int = 4
    weights_path: str | None = None
    source_experiment: str | None = None
    skip_stage1_pretrain: bool = False

    @classmethod
    def from_yaml_files(cls, experiment_yaml: Path, baseline_yaml: Path | None = None) -> "TrainingConfig":
        base = yaml.safe_load(baseline_yaml.read_text(encoding="utf-8")) if baseline_yaml and baseline_yaml.is_file() else {}
        exp = yaml.safe_load(experiment_yaml.read_text(encoding="utf-8"))
        merged = {**base, **exp}
        raw_batch = merged.get("batch")
        return cls(
            experiment_id=merged["experiment_id"],
            model_candidate=merged.get("model_candidate", "yolo26s-seg"),
            imgsz=int(merged.get("imgsz", 512)),
            batch=int(raw_batch) if raw_batch not in (None, "auto") else 4,
            optimizer=merged.get("optimizer") or "auto",
            lr0=merged.get("lr0"),
            epochs=int(merged.get("epochs", 100)),
            patience=int(merged.get("patience", 20)),
            seed=int(merged.get("seed", 42)),
            deterministic=bool(merged.get("deterministic", True)),
            amp=bool(merged.get("amp", True)),
            cache=bool(merged.get("cache", False)),
            workers=int(merged.get("workers", 4)),
            weights_path=merged.get("weights_path"),
            source_experiment=merged.get("source_experiment"),
            skip_stage1_pretrain=bool(merged.get("skip_stage1_pretrain", False)),
        )


def set_deterministic_seed(seed: int = 42, deterministic: bool = True) -> dict[str, Any]:
    """Initialize deterministic random seeds across Python, NumPy, and PyTorch."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    if deterministic and hasattr(torch.backends, "cudnn"):
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
    return {"seed": seed, "deterministic": deterministic, "cuda_seeded": torch.cuda.is_available()}


def inspect_hardware() -> dict[str, Any]:
    """Detect GPU availability and monitor VRAM status."""
    cuda_ok = bool(torch.cuda.is_available())
    if not cuda_ok:
        return {"device": "cpu", "cuda_available": False, "gpu_name": None, "vram_total_mb": 0.0}
    props = torch.cuda.get_device_properties(0)
    return {
        "device": "cuda:0",
        "cuda_available": True,
        "gpu_name": props.name,
        "vram_total_mb": round(props.total_memory / (1024 ** 2), 2),
        "vram_allocated_mb": round(torch.cuda.memory_allocated(0) / (1024 ** 2), 2),
        "vram_reserved_mb": round(torch.cuda.memory_reserved(0) / (1024 ** 2), 2),
    }


class TrainingEngine:
    """Orchestrates EXP-A, EXP-B, and two-stage EXP-C with mandatory Stage 02B safety gate."""

    def __init__(
        self,
        repo_root: Path = REPO_ROOT,
        runs_root: Path | None = None,
    ) -> None:
        self.repo_root = repo_root
        self.manager = ExperimentManager(runs_root=runs_root)

    def _resolve_model_source(self, model_name: str, weights_path: str | None = None) -> tuple[str, str, str]:
        """Resolve offline model initialization without downloading weights."""
        spec = get_model_spec(model_name)
        if spec.framework != "ultralytics":
            raise ValueError(f"Model '{model_name}' requires separate backend '{spec.framework}'.")
        if weights_path:
            wp = Path(weights_path)
            if not wp.is_file() and not wp.is_absolute():
                wp = self.repo_root / wp
            if not wp.is_file():
                raise FileNotFoundError(f"Specified local weights not found: {wp}")
            return str(wp.resolve()), "pretrained_local_weights", str(wp.resolve())
        for cand in (self.repo_root / "models" / spec.weights_filename, self.repo_root / spec.weights_filename):
            if cand.is_file():
                return str(cand.resolve()), "pretrained_local_weights", str(cand.resolve())
        return spec.config_ref, "from_scratch_yaml", spec.config_ref

    def build_execution_plan(self, cfg: TrainingConfig) -> dict[str, Any]:
        """Validate config, model compatibility, hardware, and preflight without starting training."""
        spec = get_model_spec(cfg.model_candidate)
        compat = check_ultralytics_compatibility(cfg.model_candidate)
        hw = inspect_hardware()
        seed_info = set_deterministic_seed(cfg.seed, cfg.deterministic)
        preflight = run_preflight(cfg.experiment_id, repo_root=self.repo_root, run_audits=False)
        _, training_mode, weights_source = self._resolve_model_source(cfg.model_candidate, cfg.weights_path)
        ckpt_sha256 = (
            self._compute_file_sha256(Path(weights_source))
            if training_mode == "pretrained_local_weights"
            else None
        )

        stages = ["single_stage_train"]
        skipped_stages: list[str] = []
        finetune_dataset_yaml = preflight["experiment_config"].get("dataset_yaml")
        if cfg.experiment_id == "EXP-C":
            if cfg.skip_stage1_pretrain:
                stages = ["stage2_manual_finetune"]
                skipped_stages = ["stage1_mixed_pretrain"]
                finetune_dataset_yaml = preflight["experiment_config"].get("stage2_dataset_yaml")
            else:
                stages = ["stage1_mixed_pretrain", "stage2_manual_finetune"]

        return {
            "experiment_id": cfg.experiment_id,
            "model_spec": spec.__dict__,
            "ultralytics_compatibility": compat,
            "training_mode": training_mode,
            "weights_source": weights_source,
            "source_experiment": cfg.source_experiment,
            "source_checkpoint_sha256": ckpt_sha256,
            "finetune_dataset_yaml": finetune_dataset_yaml,
            "batch": cfg.batch,
            "amp": cfg.amp,
            "cache": cfg.cache,
            "hardware": hw,
            "seed_state": seed_info,
            "stages": stages,
            "skipped_stages": skipped_stages,
            "preflight": {
                "readiness_status": preflight["readiness_status"],
                "passed": preflight["passed"],
                "issues": preflight["issues"],
            },
            "training_executed": False,
            "weights_downloaded": False,
        }

    def _run_ultralytics_stage(
        self,
        model_source: str,
        task: str,
        data_yaml: Path,
        cfg: TrainingConfig,
        stage_dir: Path,
    ) -> dict[str, Any]:
        import os
        import tempfile
        os.environ.setdefault("YOLO_CONFIG_DIR", tempfile.gettempdir())
        from ultralytics import YOLO

        device = 0 if torch.cuda.is_available() else "cpu"
        batch_val = int(cfg.batch) if cfg.batch not in (None, "auto") else 4
        model = YOLO(model_source, task=task)
        train_kwargs: dict[str, Any] = {
            "data": str(data_yaml.resolve()),
            "imgsz": cfg.imgsz,
            "epochs": cfg.epochs,
            "patience": cfg.patience,
            "batch": batch_val,
            "seed": cfg.seed,
            "deterministic": cfg.deterministic,
            "amp": cfg.amp,
            "cache": cfg.cache,
            "workers": cfg.workers,
            "device": device,
            "val": True,
            "project": str(stage_dir.parent.resolve()),
            "name": stage_dir.name,
            "exist_ok": True,
        }
        if cfg.optimizer and cfg.optimizer != "auto":
            train_kwargs["optimizer"] = cfg.optimizer
        if cfg.lr0 is not None:
            train_kwargs["lr0"] = float(cfg.lr0)

        model.train(**train_kwargs)
        weights_dir = stage_dir / "weights"
        best_ckpt = weights_dir / "best.pt"
        last_ckpt = weights_dir / "last.pt"
        completed_epochs, best_epoch = self._inspect_stage_epochs(stage_dir / "results.csv", model)
        return {
            "stage_dir": str(stage_dir),
            "best_checkpoint": str(best_ckpt) if best_ckpt.is_file() else None,
            "last_checkpoint": str(last_ckpt) if last_ckpt.is_file() else None,
            "completed_epochs": completed_epochs,
            "best_epoch": best_epoch,
        }

    @staticmethod
    def _inspect_stage_epochs(results_csv: Path, model: Any | None = None) -> tuple[int, int | None]:
        """Determine actual completed epochs and best epoch from results.csv / trainer."""
        completed = 0
        best_epoch: int | None = None
        if results_csv.is_file():
            import csv

            with results_csv.open("r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            if rows:
                try:
                    completed = int(float(rows[-1].get("epoch", len(rows))))
                except (TypeError, ValueError):
                    completed = len(rows)
                # Rank best epoch using standard YOLO fitness weights on validation metrics if present
                best_score = -1.0
                for idx, row in enumerate(rows, start=1):
                    try:
                        b50 = float(row.get("metrics/mAP50(B)", 0.0) or 0.0)
                        b5095 = float(row.get("metrics/mAP50-95(B)", 0.0) or 0.0)
                        m50 = float(row.get("metrics/mAP50(M)", 0.0) or 0.0)
                        m5095 = float(row.get("metrics/mAP50-95(M)", 0.0) or 0.0)
                        fitness = 0.1 * (b50 + m50) + 0.9 * (b5095 + m5095)
                        ep = int(float(row.get("epoch", idx)))
                        if fitness > best_score:
                            best_score = fitness
                            best_epoch = ep
                    except (TypeError, ValueError):
                        continue
        if completed == 0 and model is not None:
            trainer = getattr(model, "trainer", None)
            if trainer is not None:
                completed = int(getattr(trainer, "epoch", -1)) + 1 if getattr(trainer, "epoch", None) is not None else 0
                be = getattr(trainer, "best_epoch", None)
                if be is not None and best_epoch is None:
                    best_epoch = int(be) + 1
        return completed, best_epoch

    @staticmethod
    def _compute_file_sha256(file_path: Path) -> str:
        h = hashlib.sha256()
        with file_path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    @staticmethod
    def _compute_dataset_fingerprint(dataset_dir: Path) -> str:
        manifest_path = dataset_dir / "manifest.csv"
        if manifest_path.is_file():
            return hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        return "unknown"

    @staticmethod
    def _read_authoritative_eval_fingerprint(repo_root: Path) -> str:
        fp_path = repo_root / "docs/stage02a/evaluation_fingerprint.json"
        if fp_path.is_file():
            val = yaml.safe_load(fp_path.read_text(encoding="utf-8")).get("fingerprint_sha256")
            if val:
                return str(val)
        prov_path = repo_root / "docs/stage02a/provenance_verification.json"
        if prov_path.is_file():
            val = yaml.safe_load(prov_path.read_text(encoding="utf-8")).get("shared_evaluation_fingerprint")
            if val:
                return str(val)
        return "unknown"

    def execute_training(self, cfg: TrainingConfig, dry_run: bool = True) -> dict[str, Any]:
        """Enforce READY_FOR_STAGE_02B safety gate before controlled Ultralytics training."""
        if dry_run:
            return self.build_execution_plan(cfg)
        # Hard gate: raises RuntimeError if readiness != READY_FOR_STAGE_02B
        preflight = require_ready_for_training(cfg.experiment_id, repo_root=self.repo_root)
        spec = get_model_spec(cfg.model_candidate)
        model_source, training_mode, weights_source = self._resolve_model_source(cfg.model_candidate, cfg.weights_path)
        seed_info = set_deterministic_seed(cfg.seed, cfg.deterministic)
        hw = inspect_hardware()

        ckpt_sha256 = (
            self._compute_file_sha256(Path(weights_source))
            if training_mode == "pretrained_local_weights"
            else None
        )
        exp_cfg = preflight["experiment_config"]

        if cfg.experiment_id == "EXP-C" and cfg.skip_stage1_pretrain:
            if training_mode != "pretrained_local_weights":
                raise RuntimeError("EXP-C skip_stage1_pretrain requires a valid local checkpoint via weights_path.")
            s2_yaml = self.repo_root / exp_cfg["stage2_dataset_yaml"]
            s2_cfg = yaml.safe_load(s2_yaml.read_text(encoding="utf-8"))
            ds_path_raw = s2_cfg.get("path", "")
        else:
            ds_path_raw = preflight["dataset_config"].get("path", "")
        ds_dir = Path(ds_path_raw) if Path(ds_path_raw).is_absolute() else (self.repo_root / ds_path_raw)
        ds_fp = self._compute_dataset_fingerprint(ds_dir)
        eval_fp = self._read_authoritative_eval_fingerprint(self.repo_root)
        run_dir = self.manager.create_run_dir(cfg.experiment_id, cfg.model_candidate)
        self.manager.save_run_metadata(
            run_dir,
            {
                **cfg.__dict__,
                "training_mode": training_mode,
                "weights_source": weights_source,
                "source_checkpoint_sha256": ckpt_sha256,
                "hardware": hw,
                "seed_state": seed_info,
            },
            dataset_fingerprint=ds_fp,
            model_version=cfg.model_candidate,
            eval_fingerprint=eval_fp,
        )

        stage_outputs: dict[str, Any] = {}
        if cfg.experiment_id == "EXP-C":
            s2_yaml = self.repo_root / exp_cfg["stage2_dataset_yaml"]
            if cfg.skip_stage1_pretrain:
                stage_outputs["stage1_mixed"] = {
                    "skipped": True,
                    "reason": f"Reusing {cfg.source_experiment or 'pretrained'} checkpoint",
                    "source_checkpoint": model_source,
                    "source_checkpoint_sha256": ckpt_sha256,
                }
                s2_res = self._run_ultralytics_stage(model_source, spec.task, s2_yaml, cfg, run_dir / "stage2_manual")
            else:
                s1_yaml = self.repo_root / exp_cfg["stage1_dataset_yaml"]
                s1_res = self._run_ultralytics_stage(model_source, spec.task, s1_yaml, cfg, run_dir / "stage1_mixed")
                stage_outputs["stage1_mixed"] = s1_res
                s1_ckpt = s1_res["best_checkpoint"] or s1_res["last_checkpoint"]
                if not s1_ckpt:
                    raise RuntimeError("EXP-C stage 1 completed without producing best.pt or last.pt checkpoint.")
                s2_res = self._run_ultralytics_stage(s1_ckpt, spec.task, s2_yaml, cfg, run_dir / "stage2_manual")
            stage_outputs["stage2_manual"] = s2_res
            final_best = s2_res["best_checkpoint"]
            final_last = s2_res["last_checkpoint"]
        else:
            ds_yaml = self.repo_root / exp_cfg["dataset_yaml"]
            s_res = self._run_ultralytics_stage(model_source, spec.task, ds_yaml, cfg, run_dir / "train")
            stage_outputs["train"] = s_res
            final_best = s_res["best_checkpoint"]
            final_last = s_res["last_checkpoint"]

        if final_best or final_last:
            final_stage = stage_outputs.get("stage2_manual") or stage_outputs.get("train") or {}
            actual_epoch = final_stage.get("completed_epochs")
            if actual_epoch is None:
                actual_epoch, detected_best = self._inspect_stage_epochs(
                    Path(final_stage.get("stage_dir", "")) / "results.csv"
                )
            else:
                detected_best = final_stage.get("best_epoch")
            self.manager.record_checkpoint_manifest(
                run_dir,
                best_ckpt=final_best or "",
                last_ckpt=final_last or "",
                epoch=int(actual_epoch or 0),
                best_epoch=detected_best,
                configured_epochs=cfg.epochs,
            )

        return {
            "experiment_id": cfg.experiment_id,
            "model": cfg.model_candidate,
            "training_mode": training_mode,
            "weights_source": weights_source,
            "source_experiment": cfg.source_experiment,
            "source_checkpoint_sha256": ckpt_sha256,
            "dataset_fingerprint": ds_fp,
            "evaluation_fingerprint": eval_fp,
            "weights_downloaded": False,
            "training_executed": True,
            "run_dir": str(run_dir),
            "stages": stage_outputs,
            "hardware": hw,
        }

    def evaluate_frozen_model(
        self,
        cfg: TrainingConfig,
        checkpoint_path: Path,
        eval_split: str = "test",
        max_det: int | None = None,
        conf: float | None = None,
        iou: float | None = None,
    ) -> dict[str, Any]:
        """Run final frozen-model evaluation on val or test (never triggers training)."""
        if eval_split not in ("val", "test"):
            raise ValueError(f"Invalid eval_split: {eval_split}")
        if not checkpoint_path.is_file():
            raise FileNotFoundError(f"Frozen checkpoint not found: {checkpoint_path}")
        preflight = require_ready_for_training(cfg.experiment_id, repo_root=self.repo_root)
        ds_yaml = self.repo_root / preflight["experiment_config"]["dataset_yaml"]
        import os
        import tempfile
        os.environ.setdefault("YOLO_CONFIG_DIR", tempfile.gettempdir())
        from ultralytics import YOLO

        device = 0 if torch.cuda.is_available() else "cpu"
        batch_val = int(cfg.batch) if cfg.batch not in (None, "auto") else 4
        eval_project = (self.manager.runs_root / "eval_checks").resolve()
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        md_tag = f"_maxdet{max_det}" if max_det is not None else ""
        eval_name = f"{cfg.experiment_id}_{cfg.model_candidate}_{eval_split}{md_tag}_{ts}"

        val_kwargs: dict[str, Any] = {
            "data": str(ds_yaml.resolve()),
            "split": eval_split,
            "imgsz": cfg.imgsz,
            "batch": batch_val,
            "device": device,
            "project": str(eval_project),
            "name": eval_name,
            "exist_ok": True,
        }
        if max_det is not None:
            val_kwargs["max_det"] = int(max_det)
        if conf is not None:
            val_kwargs["conf"] = float(conf)
        if iou is not None:
            val_kwargs["iou"] = float(iou)

        model = YOLO(str(checkpoint_path.resolve()), task="segment")
        metrics = model.val(**val_kwargs)
        save_dir = str(getattr(metrics, "save_dir", eval_project / eval_name))
        return {
            "experiment_id": cfg.experiment_id,
            "checkpoint": str(checkpoint_path.resolve()),
            "eval_split": eval_split,
            "frozen_model": True,
            "output_dir": save_dir,
            "resolved_validator_settings": {
                "data": val_kwargs["data"],
                "split": eval_split,
                "imgsz": cfg.imgsz,
                "batch": batch_val,
                "device": device,
                "max_det": max_det,
                "conf": conf,
                "iou": iou,
                "project": str(eval_project),
                "name": eval_name,
            },
            "results_dict": getattr(metrics, "results_dict", {}),
        }
