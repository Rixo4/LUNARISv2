"""Unit tests for Stage 02B training pipeline (synthetic fixtures only; no actual training)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
import yaml

from ml.training.engine import TrainingConfig, TrainingEngine, inspect_hardware, set_deterministic_seed
from ml.training.evaluator import EvaluationEngine
from ml.training.experiment_manager import ExperimentManager
from ml.training.metrics import _compute_ap, compute_map, mask_iou, polygon_iou, stratify_by_boulder_size, stratify_by_geographic_group
from ml.training.model_registry import check_ultralytics_compatibility, get_model_spec
from ml.training.preflight import require_ready_for_training, run_preflight
from ml.training.runner import validate_split_policy
from ml.training.stage02a_audit import REPO_ROOT


class TrainingPipelineTests(unittest.TestCase):
    def test_01_config_loading_for_all_experiments(self):
        baseline = REPO_ROOT / "ml/configs/training_baseline.yaml"
        for exp_id, fname in [
            ("EXP-A", "experiment_a.yaml"),
            ("EXP-B", "experiment_b.yaml"),
            ("EXP-C", "experiment_c.yaml"),
        ]:
            cfg = TrainingConfig.from_yaml_files(REPO_ROOT / "ml/configs" / fname, baseline)
            self.assertEqual(cfg.experiment_id, exp_id)
            self.assertEqual(cfg.imgsz, 512)
            self.assertEqual(cfg.seed, 42)

    def test_02_model_registry_and_ultralytics_compatibility(self):
        primary = get_model_spec("yolo26s-seg")
        comp = get_model_spec("yolo11s-seg")
        self.assertEqual(primary.role, "primary_candidate")
        self.assertEqual(comp.role, "comparison_candidate")

        for name in ("yolo26s-seg", "yolo11s-seg"):
            res = check_ultralytics_compatibility(name)
            self.assertTrue(res["compatible"])
            self.assertEqual(res["model_class"], "SegmentationModel")
            self.assertFalse(res["weights_downloaded"])

        mrcnn = check_ultralytics_compatibility("bouldernet_mask_rcnn")
        self.assertFalse(mrcnn["compatible"])
        self.assertFalse(mrcnn["backend_adapter_implemented"])

    def test_03_dataset_yaml_parsing(self):
        for fname in ("dataset_manual.yaml", "dataset_mixed.yaml", "dataset_finetune.yaml"):
            parsed = yaml.safe_load((REPO_ROOT / "ml/configs" / fname).read_text(encoding="utf-8"))
            self.assertEqual(parsed["nc"], 1)
            self.assertEqual(parsed["names"][0], "boulder")
            self.assertEqual(parsed["shared_evaluation_dataset"], "shared_evaluation_v1")

    def test_04_deterministic_seed_and_hardware_inspection(self):
        s1 = set_deterministic_seed(42, True)
        a = np.random.rand(3).tolist()
        s2 = set_deterministic_seed(42, True)
        b = np.random.rand(3).tolist()
        self.assertEqual(a, b)
        self.assertEqual(s1["seed"], s2["seed"])
        hw = inspect_hardware()
        self.assertIn("cuda_available", hw)
        self.assertIn("device", hw)

    def test_05_metrics_iou_map_and_confusion_matrix(self):
        m1 = np.zeros((10, 10), dtype=bool)
        m2 = np.zeros((10, 10), dtype=bool)
        m1[2:6, 2:6] = True
        m2[2:6, 2:6] = True
        self.assertAlmostEqual(mask_iou(m1, m2), 1.0)

        p_a = [(0.1, 0.1), (0.5, 0.1), (0.5, 0.5), (0.1, 0.5)]
        p_b = [(0.1, 0.1), (0.5, 0.1), (0.5, 0.5), (0.1, 0.5)]
        self.assertAlmostEqual(polygon_iou(p_a, p_b), 1.0)

        gts = [
            {"image_id": "img1", "polygon": p_a, "max_dim_px": 4.0, "region_group": "g1"},
            {"image_id": "img2", "polygon": p_a, "max_dim_px": 12.0, "region_group": "g2"},
        ]
        preds = [
            {"image_id": "img1", "polygon": p_b, "score": 0.95, "max_dim_px": 4.0, "region_group": "g1"},
            {"image_id": "img2", "polygon": [(0.8, 0.8), (0.9, 0.8), (0.9, 0.9)], "score": 0.80, "max_dim_px": 12.0, "region_group": "g2"},
        ]
        res = compute_map(preds, gts)
        self.assertEqual(res["confusion_matrix_50"], {"tp": 1, "fp": 1, "fn": 1})
        self.assertAlmostEqual(res["precision_50"], 0.5)
        self.assertAlmostEqual(res["recall_50"], 0.5)
        self.assertGreater(res["mAP50"], 0.0)

        # Duplicate recall values in 101-point COCO AP: recalls=[0.5, 0.5, 1.0], precisions=[1.0, 0.5, 2/3]
        # Envelope: [1.0, 2/3, 2/3]; 0..0.5 (51 pts) -> 1.0, 0.51..1.0 (50 pts) -> 2/3
        ap_dup = _compute_ap(np.array([0.5, 0.5, 1.0]), np.array([1.0, 0.5, 2.0 / 3.0]))
        expected_ap = (51 * 1.0 + 50 * (2.0 / 3.0)) / 101.0
        self.assertAlmostEqual(ap_dup, expected_ap, places=6)

        # Cross-bin size stratification: GT=4.9px (small), Pred=5.2px (medium) -> matched TP in small, 0 FP in medium
        size_res = stratify_by_boulder_size(
            [{"image_id": "img1", "polygon": p_b, "score": 0.9, "max_dim_px": 5.2}],
            [{"image_id": "img1", "polygon": p_a, "max_dim_px": 4.9}],
        )
        self.assertEqual(size_res["small_le_5px"]["confusion_matrix"], {"tp": 1, "fp": 0, "fn": 0})
        self.assertEqual(size_res["medium_5_to_10px"]["confusion_matrix"], {"tp": 0, "fp": 0, "fn": 0})

        # Geographic stratification must include FP-only groups with 0 GT
        geo_res = stratify_by_geographic_group(
            [{"image_id": "img_fp", "polygon": p_b, "score": 0.9, "region_group": "fp_only_group"}],
            [{"image_id": "img_gt", "polygon": p_a, "region_group": "gt_group"}],
        )
        self.assertIn("fp_only_group", geo_res)
        self.assertEqual(geo_res["fp_only_group"]["confusion_matrix"], {"tp": 0, "fp": 1, "fn": 0})

    def test_06_evaluator_test_isolation_and_stratification(self):
        ev = EvaluationEngine()
        p = [(0.1, 0.1), (0.4, 0.1), (0.4, 0.4)]
        gts = [{"image_id": "img1", "polygon": p, "max_dim_px": 6.0, "region_group": "moon_crater0031"}]
        preds = [{"image_id": "img1", "polygon": p, "score": 0.9, "max_dim_px": 6.0, "region_group": "moon_crater0031"}]

        with self.assertRaisesRegex(ValueError, "Held-out test split"):
            ev.evaluate(preds, gts, split="test", tuning_mode=True)
        with self.assertRaisesRegex(ValueError, "Held-out test split"):
            ev.evaluate(preds, gts, split="test", tuning_mode=False, frozen_model=False)
        with self.assertRaisesRegex(ValueError, "Split policy violation"):
            validate_split_policy("test", tuning=False, frozen_model=False, mode="eval", execute=False)
        with self.assertRaisesRegex(ValueError, "Split policy violation"):
            validate_split_policy("test", tuning=False, frozen_model=True, mode="train", execute=True)
        validate_split_policy("test", tuning=False, frozen_model=True, mode="eval", execute=False)

        val_rep = ev.evaluate(preds, gts, split="val", tuning_mode=True)
        self.assertIn("medium_5_to_10px", val_rep["by_boulder_size"])
        self.assertIn("moon_crater0031", val_rep["by_geographic_group"])

    def test_07_experiment_manager_runs_checkpoints_and_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = ExperimentManager(runs_root=Path(tmp))
            rd = mgr.create_run_dir("EXP-A", "yolo26s-seg", run_tag="synthetic")
            mgr.save_run_metadata(rd, {"experiment_id": "EXP-A", "seed": 42}, "fp_abc", "yolo26s-seg")
            mgr.record_checkpoint_manifest(rd, best_ckpt="best.pt", last_ckpt="last.pt", epoch=1)
            mgr.record_metrics(rd, {"summary": {"mAP50": 0.85, "mAP50_95": 0.62, "f1_50": 0.80}})
            comp = mgr.compare_runs([rd])
            self.assertEqual(len(comp), 1)
            self.assertEqual(comp[0]["mAP50"], 0.85)
            self.assertTrue((rd / "checkpoints/checkpoint_manifest.json").is_file())

    def test_08_safety_gate_blocks_unapproved_training(self):
        import shutil
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            shutil.copytree(REPO_ROOT / "ml/configs", repo / "ml/configs")
            (repo / "scientific_data/manifests/review").mkdir(parents=True, exist_ok=True)
            (repo / "scientific_data/manifests/review/review_progress.json").write_text(
                '{"by_queue_type": {"evaluation_val_test": {"total": 98, "approved": 0, "rejected": 0, "correction_requested": 0, "unresolved": 0, "pending": 98}}}',
                encoding="utf-8",
            )
            s02a = repo / "docs/stage02a"
            s02a.mkdir(parents=True, exist_ok=True)
            for fname, payload in (
                ("g0_independent_verification.json", {"g0_passed": False, "recalculated_status": "REVIEW_REQUIRED", "failed_checks": ["7_evaluation_labels_human_approved"]}),
                ("provenance_verification.json", {"status": "BLOCKED", "shared_evaluation_approved": False, "prepared_datasets": {}, "reason": "unreviewed"}),
                ("leakage_audit.json", {"leakage_free": True, "cross_split_leaks": []}),
                ("file_integrity_report.json", {"integrity_passed": False, "status": "BLOCKED", "prepared_dir_exists": False}),
                ("yolo_label_validation.json", {"validation_passed": False, "status": "BLOCKED", "files_checked": 0}),
            ):
                (s02a / fname).write_text((__import__("json").dumps(payload)), encoding="utf-8")

            pre = run_preflight("EXP-A", repo_root=repo, run_audits=False)
            self.assertFalse(pre["passed"])
            self.assertNotEqual(pre["readiness_status"], "READY_FOR_STAGE_02B")
            with self.assertRaisesRegex(RuntimeError, "TRAINING_LOCKED"):
                require_ready_for_training("EXP-A", repo_root=repo)

            engine = TrainingEngine(repo_root=repo)
            cfg = TrainingConfig.from_yaml_files(repo / "ml/configs/experiment_a.yaml")
            plan = engine.execute_training(cfg, dry_run=True)
            self.assertFalse(plan["training_executed"])
            self.assertFalse(plan["weights_downloaded"])
            self.assertEqual(plan["training_mode"], "from_scratch_yaml")
            self.assertEqual(plan["batch"], 4)
            self.assertTrue(plan["amp"])
            self.assertFalse(plan["cache"])
            with self.assertRaisesRegex(RuntimeError, "TRAINING_LOCKED"):
                engine.execute_training(cfg, dry_run=False)

    def test_09_execute_training_saves_evaluation_fingerprint_metadata(self):
        import hashlib
        import json
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            engine = TrainingEngine(repo_root=REPO_ROOT, runs_root=Path(tmp))
            cfg = TrainingConfig.from_yaml_files(REPO_ROOT / "ml/configs/experiment_a.yaml")
            cfg.epochs = 1
            fake_stage = {
                "stage_dir": str(Path(tmp) / "train"),
                "best_checkpoint": str(Path(tmp) / "best.pt"),
                "last_checkpoint": str(Path(tmp) / "last.pt"),
            }
            with patch.object(engine, "_run_ultralytics_stage", return_value=fake_stage):
                res = engine.execute_training(cfg, dry_run=False)
            self.assertTrue(res["training_executed"])
            meta = json.loads((Path(res["run_dir"]) / "run_metadata.json").read_text(encoding="utf-8"))
            ds_fp_expected = hashlib.sha256((REPO_ROOT / "scientific_data/prepared/lunar_manual_v1/manifest.csv").read_bytes()).hexdigest()
            eval_fp_expected = json.loads((REPO_ROOT / "docs/stage02a/evaluation_fingerprint.json").read_text(encoding="utf-8"))["fingerprint_sha256"]
            self.assertEqual(meta["dataset_fingerprint"], ds_fp_expected)
            self.assertEqual(meta["evaluation_fingerprint"], eval_fp_expected)
            self.assertNotEqual(meta["dataset_fingerprint"], meta["evaluation_fingerprint"])
            self.assertEqual(meta["model_version"], "yolo26s-seg")

    def test_10_frozen_eval_cli_and_validator_forwarding(self):
        import tempfile
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch
        from ml.training.runner import build_parser

        parser = build_parser()
        args_default = parser.parse_args(["--experiment", "EXP-A", "--mode", "eval", "--eval-split", "val"])
        self.assertIsNone(args_default.max_det)
        self.assertIsNone(args_default.conf)
        self.assertIsNone(args_default.iou)

        args_custom = parser.parse_args([
            "--experiment", "EXP-B", "--mode", "eval", "--eval-split", "val",
            "--max-det", "300", "--conf", "0.25", "--iou", "0.6",
        ])
        self.assertEqual(args_custom.max_det, 300)
        self.assertAlmostEqual(args_custom.conf, 0.25)
        self.assertAlmostEqual(args_custom.iou, 0.6)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ckpt = tmp_path / "best.pt"
            ckpt.write_bytes(b"fake-ckpt")
            engine = TrainingEngine(repo_root=REPO_ROOT, runs_root=tmp_path)
            cfg = TrainingConfig.from_yaml_files(REPO_ROOT / "ml/configs/experiment_a.yaml")

            captured_kwargs = []

            class _FakeYOLO:
                def __init__(self, *a, **kw):
                    pass

                def val(self, **kw):
                    captured_kwargs.append(kw)
                    return SimpleNamespace(
                        save_dir=Path(kw["project"]) / kw["name"],
                        results_dict={"metrics/mAP50(B)": 0.5},
                    )

            with patch("ultralytics.YOLO", _FakeYOLO):
                res_omitted = engine.evaluate_frozen_model(cfg, ckpt, eval_split="val")
                res_explicit = engine.evaluate_frozen_model(
                    cfg, ckpt, eval_split="val", max_det=300, conf=0.25, iou=0.6
                )

            self.assertNotIn("max_det", captured_kwargs[0])
            self.assertNotIn("conf", captured_kwargs[0])
            self.assertNotIn("iou", captured_kwargs[0])
            self.assertTrue(captured_kwargs[0]["project"].endswith("eval_checks"))

            self.assertEqual(captured_kwargs[1]["max_det"], 300)
            self.assertEqual(captured_kwargs[1]["conf"], 0.25)
            self.assertEqual(captured_kwargs[1]["iou"], 0.6)
            self.assertEqual(res_explicit["resolved_validator_settings"]["max_det"], 300)
            self.assertEqual(res_explicit["resolved_validator_settings"]["conf"], 0.25)
            self.assertEqual(res_explicit["resolved_validator_settings"]["iou"], 0.6)
            self.assertIn("eval_checks", res_explicit["output_dir"])
            self.assertEqual(res_omitted["results_dict"]["metrics/mAP50(B)"], 0.5)

    def test_11_exp_c_checkpoint_reuse_and_skipped_stage1(self):
        import hashlib
        import json
        import tempfile
        from unittest.mock import patch

        baseline = REPO_ROOT / "ml/configs/training_baseline.yaml"
        cfg = TrainingConfig.from_yaml_files(REPO_ROOT / "ml/configs/experiment_c.yaml", baseline)
        self.assertEqual(cfg.experiment_id, "EXP-C")
        self.assertEqual(cfg.source_experiment, "EXP-B")
        self.assertTrue(cfg.skip_stage1_pretrain)
        self.assertEqual(cfg.seed, 42)
        self.assertEqual(cfg.optimizer, "auto")
        self.assertEqual(cfg.imgsz, 512)
        self.assertEqual(cfg.epochs, 100)
        self.assertEqual(cfg.patience, 20)

        exp_b_ckpt = (REPO_ROOT / "runs/stage02b/EXP-B_yolo26s-seg_20261207T172232Z/train/weights/best.pt").resolve()
        if not exp_b_ckpt.is_file():
            self.skipTest(
                "EXP-B checkpoint not present in repository (*.pt excluded in .gitignore); "
                "obtain runs/stage02b/EXP-B_yolo26s-seg_20261207T172232Z/train/weights/best.pt from GPU workstation"
            )
        expected_sha256 = hashlib.sha256(exp_b_ckpt.read_bytes()).hexdigest()

        with tempfile.TemporaryDirectory() as tmp:
            engine = TrainingEngine(repo_root=REPO_ROOT, runs_root=Path(tmp))
            plan = engine.execute_training(cfg, dry_run=True)
            self.assertFalse(plan["training_executed"])
            self.assertEqual(plan["training_mode"], "pretrained_local_weights")
            self.assertEqual(Path(plan["weights_source"]).resolve(), exp_b_ckpt)
            self.assertEqual(plan["source_experiment"], "EXP-B")
            self.assertEqual(plan["source_checkpoint_sha256"], expected_sha256)
            self.assertEqual(plan["stages"], ["stage2_manual_finetune"])
            self.assertEqual(plan["skipped_stages"], ["stage1_mixed_pretrain"])
            self.assertEqual(plan["finetune_dataset_yaml"], "ml/configs/dataset_manual.yaml")

            calls = []

            def _fake_stage(model_source, task, data_yaml, stage_cfg, stage_dir):
                calls.append((model_source, task, data_yaml, stage_dir))
                return {
                    "stage_dir": str(stage_dir),
                    "best_checkpoint": str(stage_dir / "weights/best.pt"),
                    "last_checkpoint": str(stage_dir / "weights/last.pt"),
                    "completed_epochs": 21,
                    "best_epoch": 1,
                }

            with patch.object(engine, "_run_ultralytics_stage", side_effect=_fake_stage):
                res = engine.execute_training(cfg, dry_run=False)

            self.assertEqual(len(calls), 1)
            self.assertEqual(Path(calls[0][0]).resolve(), exp_b_ckpt)
            self.assertEqual(calls[0][2].resolve(), (REPO_ROOT / "ml/configs/dataset_manual.yaml").resolve())
            self.assertEqual(calls[0][3].name, "stage2_manual")
            self.assertTrue(res["stages"]["stage1_mixed"]["skipped"])
            self.assertEqual(res["source_experiment"], "EXP-B")
            self.assertEqual(res["source_checkpoint_sha256"], expected_sha256)

            meta = json.loads((Path(res["run_dir"]) / "run_metadata.json").read_text(encoding="utf-8"))
            ds_fp_expected = hashlib.sha256((REPO_ROOT / "scientific_data/prepared/lunar_manual_v1/manifest.csv").read_bytes()).hexdigest()
            eval_fp_expected = json.loads((REPO_ROOT / "docs/stage02a/evaluation_fingerprint.json").read_text(encoding="utf-8"))["fingerprint_sha256"]
            self.assertEqual(meta["source_experiment"], "EXP-B")
            self.assertEqual(meta["source_checkpoint_sha256"], expected_sha256)
            self.assertEqual(meta["dataset_fingerprint"], ds_fp_expected)
            self.assertEqual(meta["evaluation_fingerprint"], eval_fp_expected)

    def test_12_checkpoint_manifest_records_actual_completed_epochs(self):
        import json
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            engine = TrainingEngine(repo_root=REPO_ROOT, runs_root=Path(tmp))
            cfg = TrainingConfig.from_yaml_files(REPO_ROOT / "ml/configs/experiment_a.yaml")
            cfg.epochs = 100

            def _fake_early_stop(model_source, task, data_yaml, stage_cfg, stage_dir):
                (stage_dir / "weights").mkdir(parents=True, exist_ok=True)
                best_p = stage_dir / "weights/best.pt"
                last_p = stage_dir / "weights/last.pt"
                best_p.write_bytes(b"b")
                last_p.write_bytes(b"l")
                (stage_dir / "results.csv").write_text(
                    "epoch,metrics/mAP50(B),metrics/mAP50-95(B),metrics/mAP50(M),metrics/mAP50-95(M)\n"
                    "1,0.60,0.23,0.27,0.06\n"
                    "21,0.56,0.20,0.22,0.04\n",
                    encoding="utf-8",
                )
                completed, best_ep = engine._inspect_stage_epochs(stage_dir / "results.csv")
                return {
                    "stage_dir": str(stage_dir),
                    "best_checkpoint": str(best_p),
                    "last_checkpoint": str(last_p),
                    "completed_epochs": completed,
                    "best_epoch": best_ep,
                }

            with patch.object(engine, "_run_ultralytics_stage", side_effect=_fake_early_stop):
                res = engine.execute_training(cfg, dry_run=False)
            manifest = json.loads((Path(res["run_dir"]) / "checkpoints/checkpoint_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["epoch"], 21)
            self.assertEqual(manifest["best_epoch"], 1)
            self.assertEqual(manifest["configured_epochs"], 100)

    def test_13_readiness_preserves_verified_report_when_external_artifacts_missing(self):
        import json
        import tempfile
        from ml.training.readiness import evaluate_training_readiness

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            s02a = repo / "docs/stage02a"
            s02a.mkdir(parents=True, exist_ok=True)
            verified_payload = {
                "status": "READY_FOR_STAGE_02B",
                "ready_for_stage_02b": True,
                "training_executed": False,
                "requirements": {},
                "blockers": [],
            }
            rep_path = s02a / "training_readiness_report.json"
            rep_path.write_text(json.dumps(verified_payload), encoding="utf-8")
            rep = evaluate_training_readiness(repo, run_audits=True, preserve_historical_if_missing_artifacts=True)
            self.assertTrue(rep["ready_for_stage_02b"])
            self.assertTrue(rep["preserved_historical_report"])
            self.assertEqual(json.loads(rep_path.read_text(encoding="utf-8"))["status"], "READY_FOR_STAGE_02B")


if __name__ == "__main__":
    unittest.main()
