"""Model Registry Service isolating server-side checkpoints & Stage 02 evidence (Task 05)."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.core.config import BackendSettings
from backend.repositories.base import ModelRepository
from science.uncertainty.confidence import DetectionConfidenceIntelligence
from science.uncertainty.detectability import DetectabilityRegistry


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ModelRegistryService:
    """Manages registered AI models (`EXP-C` fallback + pending `E01`/`E05`) safely."""

    def __init__(
        self,
        *,
        settings: BackendSettings,
        model_repo: ModelRepository,
    ) -> None:
        self._settings = settings
        self._repo = model_repo
        self._det_reg = DetectabilityRegistry.from_workspace(repo_root=settings.repo_root)
        self._conf_reg = DetectionConfidenceIntelligence.from_workspace(repo_root=settings.repo_root)
        self._internal_ckpt_paths: dict[str, Path] = {}
        self.bootstrap_defaults()

    def bootstrap_defaults(self) -> None:
        """Inspect verified workspace checkpoints & benchmarks on startup without faking weights."""
        root = self._settings.repo_root
        rec_path = root / "docs" / "stage02b" / "final_model_record.json"
        bench_path = root / "docs" / "stage02b" / "exp_c_validation_benchmark.json"

        ckpt_rel = "runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt"
        exp_c_sha = "373073d0b41b710206278d541d7edc17d552c3fdaf4989c537058fa4ea9ff645"
        val_metrics: dict[str, Any] = {}
        val_full_metrics: dict[str, Any] = {}
        test_full_metrics: dict[str, Any] = {}
        if rec_path.exists():
            rec_data = json.loads(rec_path.read_text(encoding="utf-8"))
            mblock = rec_data.get("model") or {}
            ckpt_rel = str(mblock.get("checkpoint_path") or ckpt_rel)
            exp_c_sha = str(mblock.get("checkpoint_sha256") or exp_c_sha).lower()
            sel = rec_data.get("selection") or {}
            val_metrics = dict((sel.get("comparison") or {}).get("EXP-C") or {})
            val_full_metrics = dict((rec_data.get("validation") or {}).get("metrics") or {})
            test_full_metrics = dict((rec_data.get("final_test") or {}).get("metrics") or {})

        ckpt_abs = (root / ckpt_rel).resolve()
        ckpt_avail = ckpt_abs.is_file()
        if ckpt_avail:
            h = hashlib.sha256()
            with ckpt_abs.open("rb") as f:
                for chunk in iter(lambda: f.read(65536), b""):
                    h.update(chunk)
            exp_c_sha = h.hexdigest().lower()
            self._internal_ckpt_paths["lunaris-v3-exp-c-yolo26s-seg"] = ckpt_abs

        bench_summary: dict[str, Any] = {}
        bench_methods_full: dict[str, Any] = {}
        if bench_path.exists():
            try:
                bdata = json.loads(bench_path.read_text(encoding="utf-8"))
                for k, mv in (bdata.get("methods") or {}).items():
                    bench_summary[k] = (mv.get("mask") or {}).get("best_f1_point")
                    box_blk = mv.get("box") or {}
                    mask_blk = mv.get("mask") or {}
                    bench_methods_full[k] = {
                        "box_ap50": box_blk.get("AP50") or box_blk.get("ap50"),
                        "box_best_f1": box_blk.get("best_f1_point"),
                        "box_ece_isotonic": (
                            ((box_blk.get("calibration") or {}).get("leave_one_group_out_isotonic") or {}).get("ece")
                            or ((box_blk.get("calibration") or {}).get("isotonic") or {}).get("ece")
                        ),
                        "mask_ap50_vector": mask_blk.get("AP50") or mask_blk.get("ap50"),
                        "mask_best_f1": mask_blk.get("best_f1_point"),
                        "mask_ece_raw": ((mask_blk.get("calibration") or {}).get("raw") or {}).get("ece"),
                        "mask_ece_isotonic": (
                            ((mask_blk.get("calibration") or {}).get("leave_one_group_out_isotonic") or {}).get("ece")
                            or ((mask_blk.get("calibration") or {}).get("isotonic") or {}).get("ece")
                        ),
                    }
            except Exception:
                pass

        cal_profiles = [
            prof
            for prof in ("quick_scan", "regional_scan", "precision_scan")
            if self._conf_reg.calibrate_score(
                0.5,
                checkpoint_sha256=exp_c_sha,
                profile_id=prof,
                inference_method="standard_yolo" if prof == "quick_scan" else ("adaptive_multiscale" if prof == "precision_scan" else "overlapping_tiled_native"),
            ).applicable
        ]
        # Query DetectabilityRegistry dynamically by exact checkpoint SHA-256 (never hardcode!)
        det_profiles = [
            prof
            for prof in ("quick_scan", "regional_scan", "precision_scan")
            if self._det_reg.evaluate(
                checkpoint_sha256=exp_c_sha,
                profile_id=prof,
                source_gsd_m_per_px=0.6,
                required_diameter_m=3.6,
                detector_g1_optimized=False,
                require_g1_validation=False,
            ).eval_fingerprint_sha256 is not None
        ]

        combined_val_metrics: dict[str, Any] = {
            **val_metrics,
            "val_box_precision": (val_full_metrics.get("box") or {}).get("precision"),
            "val_box_recall": (val_full_metrics.get("box") or {}).get("recall"),
            "val_mask_precision": (val_full_metrics.get("mask") or {}).get("precision"),
            "val_mask_recall": (val_full_metrics.get("mask") or {}).get("recall"),
            "test_54img_box_precision": (test_full_metrics.get("box") or {}).get("precision"),
            "test_54img_box_recall": (test_full_metrics.get("box") or {}).get("recall"),
            "test_54img_box_mAP50": (test_full_metrics.get("box") or {}).get("mAP50"),
            "test_54img_mask_mAP50": (test_full_metrics.get("mask") or {}).get("mAP50"),
            "mask_best_f1_by_method": bench_summary,
            "vector_benchmark_by_method": bench_methods_full,
        }

        exp_c_meta = {
            "scientifically_optimized": False,
            "status_label": "FALLBACK_OPERATIONAL_G1_PENDING" if ckpt_avail else "CHECKPOINT_MISSING",
            "supported_inference_profiles": ["quick_scan", "regional_scan", "precision_scan"],
            "validation_metrics": combined_val_metrics,
            "validation_methodology": "Stage 02B frozen 44-img shared_evaluation_v1/val (2,803 GT) + 54-img test once; 0.2684 is mask_ratio=4 raster vs 0.5153-0.5505 vector AP50; regional_scan unbenchmarked on tiles.",
            "calibration_available_profiles": cal_profiles,
            "detectability_available_profiles": det_profiles,
            "limitations": [
                "Gate G1 NOT_PASSED: Ultralytics mask_ratio=4 raster mAP50 is 0.2684 (vector mask AP50 0.5153 quick / 0.5505 precision); >5 px recall (~0.61-0.70) below 90% target.",
                "regional_scan lacks direct tile-level benchmark entry in exp_c_validation_benchmark.json.",
                "Zero validation GT labels below ~2.0 m / 1-3 px band; test split already evaluated once (no fresh blind test).",
            ],
        }
        self._repo.upsert(
            {
                "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                "architecture": "yolo26s-seg",
                "checkpoint_available": ckpt_avail,
                "checkpoint_sha256": exp_c_sha if ckpt_avail else None,
                "g1_status": "G1_NOT_PASSED_FALLBACK_ACTIVE",
                "is_fallback": True,
                "metadata": exp_c_meta,
                "updated_utc": _utc_now(),
            }
        )

        # Register pending GPU comparators honestly as unavailable until real weights exist
        pending_specs = [
            (
                "e01-yolo26s-seg-coco",
                "yolo26s-seg",
                "E01 COCO-pretrained RTX 5070 GPU baseline (pending teammate execution).",
            ),
            (
                "e05-yolo11s-seg-comparator",
                "yolo11s-seg",
                "E05 YOLO11s-seg architecture comparator (pending teammate GPU execution).",
            ),
        ]
        for mid, arch, note in pending_specs:
            self._repo.upsert(
                {
                    "model_id": mid,
                    "architecture": arch,
                    "checkpoint_available": False,
                    "checkpoint_sha256": None,
                    "g1_status": "NOT_TRAINED_PENDING_GPU",
                    "is_fallback": False,
                    "metadata": {
                        "scientifically_optimized": False,
                        "status_label": "UNAVAILABLE_PENDING_GPU_TRAINING",
                        "supported_inference_profiles": ["quick_scan", "regional_scan", "precision_scan"],
                        "validation_metrics": {},
                        "validation_methodology": note,
                        "calibration_available_profiles": [],
                        "detectability_available_profiles": [],
                        "limitations": [note, "Checkpoint weights not present on workspace; cannot execute inference."],
                    },
                    "updated_utc": _utc_now(),
                }
            )

    def list_models(self) -> list[dict[str, Any]]:
        rows = self._repo.list_all()
        return [self._to_summary(r) for r in rows]

    def get_model(self, model_id: str) -> dict[str, Any] | None:
        row = self._repo.get(model_id)
        if not row:
            return None
        meta = row["metadata"]
        return {
            **self._to_summary(row),
            "validation_metrics": meta.get("validation_metrics") or {},
            "validation_methodology": meta.get("validation_methodology", ""),
            "calibration_available_profiles": meta.get("calibration_available_profiles") or [],
            "detectability_available_profiles": meta.get("detectability_available_profiles") or [],
            "limitations": meta.get("limitations") or [],
        }

    def get_model_capabilities(self, model_id: str) -> dict[str, Any] | None:
        row = self._repo.get(model_id)
        if not row:
            return None
        meta = row["metadata"]
        avail = row["checkpoint_available"]
        cal_profs = set(meta.get("calibration_available_profiles") or [])
        det_profs = set(meta.get("detectability_available_profiles") or [])
        profiles: dict[str, dict[str, Any]] = {}
        for prof in meta.get("supported_inference_profiles") or []:
            profiles[prof] = {
                "inference_ready": avail,
                "calibration_ready": avail and (prof in cal_profs),
                "detectability_ready": avail and (prof in det_profs),
                "g1_approved": avail and bool(meta.get("scientifically_optimized", False)),
            }
        return {
            "model_id": row["model_id"],
            "checkpoint_available": avail,
            "checkpoint_sha256": row["checkpoint_sha256"],
            "g1_status": row["g1_status"],
            "profiles": profiles,
            "limitations": meta.get("limitations") or [],
        }

    def resolve_server_checkpoint_path(self, model_id: str) -> Path | None:
        """Resolve verified server-managed checkpoint path ONLY (blocks arbitrary paths)."""
        row = self._repo.get(model_id)
        if row is None:
            raise KeyError(f"Unknown model_id: {model_id}")
        if not row["checkpoint_available"]:
            return None
        return self._internal_ckpt_paths.get(model_id)

    def _to_summary(self, row: dict[str, Any]) -> dict[str, Any]:
        meta = row["metadata"]
        return {
            "model_id": row["model_id"],
            "architecture": row["architecture"],
            "checkpoint_available": row["checkpoint_available"],
            "checkpoint_sha256": row["checkpoint_sha256"],
            "g1_status": row["g1_status"],
            "scientifically_optimized": bool(meta.get("scientifically_optimized", False)),
            "is_fallback": row["is_fallback"],
            "status_label": meta.get("status_label", "UNKNOWN"),
            "supported_inference_profiles": meta.get("supported_inference_profiles") or [],
        }
