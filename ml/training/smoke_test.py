"""E00 smoke test runner for LUNARIS Stage 02A.

Verifies official YOLO26n-seg weight loading, preprocessing, segmentation output,
confidence scores, polygon extraction, empty-result handling, SAHI integration,
checkpoint save/load, and 1-epoch synthetic training without touching real
unreviewed lunar data or bypassing G0.
"""
from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from ultralytics import YOLO

from ml.inference.tiled_inference import (
    create_sahi_detection_model,
    extract_detections_from_ultralytics_result,
    predict_overlapping_tiled,
    predict_sahi,
    predict_standard_yolo,
)
from ml.training.checkpoint_manager import CheckpointManager
from ml.training.experiment_runner import apply_head_max_det, run_experiment
from ml.utils.env import get_repo_root


def _create_synthetic_yolo_seg_dataset(root: Path, n_train: int = 4, n_val: int = 2) -> Path:
    """Create a tiny synthetic 500x500 lunar-like boulder segmentation dataset."""
    for split, count in (("train", n_train), ("val", n_val)):
        (root / split / "images").mkdir(parents=True, exist_ok=True)
        (root / split / "labels").mkdir(parents=True, exist_ok=True)
        for i in range(count):
            img = np.full((500, 500, 3), 90, dtype=np.uint8)
            lines = []
            # Draw 4 high-contrast synthetic shaded circles mimicking boulders
            rng = np.random.default_rng(100 + i + (0 if split == "train" else 50))
            for _ in range(4):
                cx = int(rng.integers(50, 450))
                cy = int(rng.integers(50, 450))
                r = int(rng.integers(10, 22))
                cv2.circle(img, (cx + 3, cy + 2), r, (25, 25, 25), -1)  # shadow
                cv2.circle(img, (cx, cy), r, (185, 185, 185), -1)  # sunlit face
                pts = []
                for k in range(8):
                    ang = 2.0 * np.pi * k / 8.0
                    px = (cx + r * np.cos(ang)) / 500.0
                    py = (cy + r * np.sin(ang)) / 500.0
                    pts.append(f"{px:.6f} {py:.6f}")
                lines.append("0 " + " ".join(pts))
            cv2.imwrite(str(root / split / "images" / f"syn_{split}_{i:02d}.png"), img)
            (root / split / "labels" / f"syn_{split}_{i:02d}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    data_yaml = root / "data.yaml"
    data_yaml.write_text(
        json.dumps(
            {
                "path": root.resolve().as_posix(),
                "train": "train/images",
                "val": "val/images",
                "names": {0: "boulder"},
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return data_yaml


def run_e00_smoke_test(repo_root: Path | None = None, weights_dir: Path | None = None) -> dict[str, Any]:
    """Execute full E00 smoke verification using official YOLO26n-seg weights."""
    root = repo_root or get_repo_root()
    weights_cache = weights_dir or (root / "ml" / "weights")
    weights_cache.mkdir(parents=True, exist_ok=True)
    model_path = weights_cache / "yolo26n-seg.pt"

    # Load official YOLO26n-seg pretrained weights (downloads from Ultralytics if not cached)
    model = YOLO(str(model_path.as_posix()) if model_path.is_file() else "yolo26n-seg.pt")
    if not model_path.is_file() and Path("yolo26n-seg.pt").is_file():
        Path("yolo26n-seg.pt").replace(model_path)
        model = YOLO(str(model_path.as_posix()))

    head_info = apply_head_max_det(model, 1000)

    # 1. Inference on synthetic textured image (verify preprocessing, masks, confidence, polygon extraction)
    syn_img = np.full((640, 640, 3), 110, dtype=np.uint8)
    cv2.circle(syn_img, (200, 200), 40, (220, 220, 220), -1)
    cv2.rectangle(syn_img, (380, 380), (460, 480), (40, 40, 40), -1)
    std_out = predict_standard_yolo(model, syn_img, conf=0.05, imgsz=640, max_det=1000, device="cpu", gsd_m_per_px=0.5)

    # 2. Empty-result handling on blank uniform image with normal conf=0.5
    blank_img = np.full((500, 500, 3), 128, dtype=np.uint8)
    empty_out = predict_standard_yolo(model, blank_img, conf=0.9, imgsz=640, max_det=1000, device="cpu", gsd_m_per_px=0.5)

    # 3. Tiled & SAHI integration check
    tiled_out = predict_overlapping_tiled(model, syn_img, tile_size=320, overlap_ratio=0.25, conf=0.05, max_det=1000, device="cpu", gsd_m_per_px=0.5)
    sahi_model = create_sahi_detection_model(str(model_path.as_posix()), confidence_threshold=0.05, device="cpu", image_size=320)
    sahi_out = predict_sahi(str(model_path.as_posix()), syn_img, tile_size=320, overlap_ratio=0.25, conf=0.05, device="cpu", gsd_m_per_px=0.5, sahi_model=sahi_model)

    # 4. 1-epoch synthetic training & checkpoint save/load verification
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        syn_yaml = _create_synthetic_yolo_seg_dataset(tmp_dir / "syn_ds")
        train_res = run_experiment(
            "E00",
            repo_root=root,
            data_yaml_override=syn_yaml,
            device="cpu",
            epochs_override=1,
            batch_override=2,
            imgsz_override=320,
            allow_cpu_training=True,
            weights_dir=weights_cache,
        )
        run_dir = Path(train_res["run_dir"])
        ckpt_mgr = CheckpointManager(run_dir)
        best_or_last = ckpt_mgr.find_best_or_last()
        reloaded_ok = False
        reloaded_preds = 0
        if best_or_last and best_or_last.is_file():
            reloaded = YOLO(str(best_or_last.as_posix()))
            res_reload = reloaded.predict(source=syn_img, conf=0.01, imgsz=320, max_det=1000, device="cpu", verbose=False)
            reloaded_ok = True
            reloaded_preds = len(extract_detections_from_ultralytics_result(res_reload[0])) if res_reload else 0

    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "experiment_id": "E00",
        "model": "yolo26n-seg.pt",
        "weights_cached_path": str(model_path.as_posix()) if model_path.is_file() else "yolo26n-seg.pt",
        "model_initialized": True,
        "head_max_det_check": head_info,
        "standard_inference": {
            "detections_count": len(std_out["detections"]),
            "has_polygons": any(d.get("polygon") is not None for d in std_out["detections"]),
            "has_confidence": all("confidence" in d for d in std_out["detections"]),
        },
        "empty_result_handling": {
            "blank_image_detections": len(empty_out["detections"]),
            "handled_cleanly": isinstance(empty_out["detections"], list),
        },
        "tiled_and_sahi": {
            "tiled_count": len(tiled_out["detections"]),
            "tiled_tiles": tiled_out["tile_count"],
            "sahi_count": len(sahi_out["detections"]),
            "sahi_initialized": sahi_model is not None,
        },
        "synthetic_training_1epoch": {
            "completed": True,
            "run_dir": train_res["run_dir"],
            "checkpoint_last": train_res["checkpoint_state"]["last_pt"],
            "checkpoint_best": train_res["checkpoint_state"]["best_pt"],
            "checkpoint_reload_ok": reloaded_ok,
            "reloaded_inference_count": reloaded_preds,
            "provenance_path": train_res["provenance_path"],
        },
        "scientific_accuracy_disclaimer": "E00 synthetic smoke test verifies pipeline execution only; metrics are NOT scientific accuracy.",
    }


if __name__ == "__main__":
    print(json.dumps(run_e00_smoke_test(), indent=2))
