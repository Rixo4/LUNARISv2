"""Automated tests for LUNARIS Stage 02A ML training & perception infrastructure."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ml.evaluation.benchmark import benchmark_inference_method
from ml.evaluation.metrics import evaluate_detections
from ml.inference.measurement import measure_boulder_polygon, summarize_detectability_by_gsd
from ml.inference.region_refinement import refine_selected_regions, select_refinement_regions
from ml.inference.tiled_inference import (
    deduplicate_detections,
    extract_detections_from_ultralytics_result,
    generate_tile_windows,
)
from ml.training.checkpoint_manager import CheckpointManager
from ml.training.experiment_runner import (
    apply_head_max_det,
    load_experiment_bundle,
    load_experiment_registry,
    translate_ultralytics_args,
)
from ml.training.colab_preflight import run_preflight, verify_g0_gate
from ml.utils.env import collect_hardware_report, get_repo_root
from ml.utils.seeding import set_deterministic_seed


class _FakeTensor:
    def __init__(self, arr):
        self._arr = np.asarray(arr)

    def __len__(self):
        return len(self._arr)

    def cpu(self):
        return self

    def numpy(self):
        return self._arr


class _FakeBoxes:
    def __init__(self, xyxy, conf, cls):
        self.xyxy = _FakeTensor(xyxy)
        self.conf = _FakeTensor(conf)
        self.cls = _FakeTensor(cls)

    def __len__(self):
        return len(self.xyxy)


class Stage02ATests(unittest.TestCase):
    def test_real_workspace_g0_enforcement(self):
        """Real workspace preflight and G0 status accurately reflect actual manifest state."""
        root = get_repo_root()
        g0_disk = json.loads((root / "scientific_data" / "manifests" / "g0_readiness_report.json").read_text(encoding="utf-8"))
        gate = verify_g0_gate(root, dataset_key="EXP-A")
        self.assertEqual(gate["g0_passed"], bool(g0_disk["g0_passed"]))
        for exp_id in ("E01", "E02", "E05", "E06", "E07", "E08", "E10"):
            pf = run_preflight(exp_id, repo_root=root)
            if gate["approved_for_scientific_training"]:
                # On CPU-only local machine, E01+ still requires GPU environment
                self.assertIn(pf["status"], ("GPU_ENVIRONMENT_REQUIRED", "READY_FOR_TRAINING"))
            else:
                self.assertFalse(pf["can_launch_training"], f"{exp_id} unexpectedly allowed")
                self.assertEqual(pf["status"], "SCIENTIFIC_REVIEW_REQUIRED")

    def test_preflight_blocks_leakage_and_allows_valid_synthetic_g0(self):
        """Preflight rejects geographic leakage and passes only when G0 + exports are valid."""
        real_root = get_repo_root()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            # Symlink or copy configs/experiments so registry loads
            (tmp_root / "ml" / "configs").mkdir(parents=True)
            for sub in ("experiments", "models", "augmentations"):
                src = real_root / "ml" / "configs" / sub
                dst = tmp_root / "ml" / "configs" / sub
                dst.mkdir(parents=True)
                for f in src.iterdir():
                    if f.is_file():
                        dst.write_bytes(f.read_bytes()) if False else (dst / f.name).write_bytes(f.read_bytes())

            man = tmp_root / "scientific_data" / "manifests"
            man.mkdir(parents=True)
            prep = tmp_root / "scientific_data" / "prepared" / "lunar_manual_v1"
            prep.mkdir(parents=True)
            (prep / "data.yaml").write_text('{"path": ".", "names": {0: "boulder"}}', encoding="utf-8")
            (prep / "approval_records.json").write_text("[]", encoding="utf-8")

            (man / "g0_readiness_report.json").write_text(
                json.dumps({"g0_passed": True, "gate": "G0_PASSED", "unresolved_blockers": []}),
                encoding="utf-8",
            )
            (man / "experiment_dataset_manifest.json").write_text(
                json.dumps(
                    {
                        "shared_evaluation": {"approved_for_evaluation": True},
                        "experiments": {"EXP-A": {"name": "lunar_manual_v1", "approved_for_training": True}},
                    }
                ),
                encoding="utf-8",
            )
            # Case 1: leakage_free=False must block
            (man / "split_validation_report_v2.json").write_text(
                json.dumps({"leakage_free": False, "coldspots_in_eval_splits": 0}),
                encoding="utf-8",
            )
            gate_leak = verify_g0_gate(tmp_root, dataset_key="EXP-A")
            self.assertFalse(gate_leak["approved_for_scientific_training"])

            # Case 2: leakage_free=True, coldspots_in_eval_splits=0 -> approved
            (man / "split_validation_report_v2.json").write_text(
                json.dumps({"leakage_free": True, "coldspots_in_eval_splits": 0}),
                encoding="utf-8",
            )
            gate_ok = verify_g0_gate(tmp_root, dataset_key="EXP-A")
            self.assertTrue(gate_ok["approved_for_scientific_training"])

            # Verify missing approval_records.json fails integrity gate
            (prep / "approval_records.json").unlink()
            gate_missing = verify_g0_gate(tmp_root, dataset_key="EXP-A")
            self.assertFalse(gate_missing["approved_for_scientific_training"])

    def test_experiment_registry_and_arg_translation(self):
        root = get_repo_root()
        reg = load_experiment_registry(root)
        expected_ids = {f"E{i:02d}" for i in range(13)}
        self.assertEqual(set(reg["experiments"].keys()), expected_ids)
        self.assertEqual(reg.get("primary_baseline_experiment"), "E01")

        bundle = load_experiment_bundle("E01", root)
        args = translate_ultralytics_args(
            bundle,
            data_yaml=root / "ml" / "configs" / "experiments" / "E01_manual_baseline.yaml",
            project_dir=root / "ml" / "runs",
            run_name="test_run",
            device="cpu",
        )
        # batch='auto' must be translated to integer (2 on CPU), amp disabled on CPU, max_det=1000
        self.assertIsInstance(args["batch"], int)
        self.assertGreater(args["batch"], 0)
        self.assertFalse(args["amp"])
        self.assertEqual(args["max_det"], 1000)
        self.assertEqual(args["mask_ratio"], 2)
        self.assertEqual(args["imgsz"], 640)

    def test_environment_detection_and_seeding(self):
        hw = collect_hardware_report(get_repo_root())
        self.assertIn("cpu", hw)
        self.assertGreater(hw["ram_gb"] or 0, 0)
        self.assertGreater(hw["disk"]["free_gb"], 0)
        self.assertIn("training_recommendation", hw)
        self.assertFalse(hw["training_recommendation"]["allow_full_cpu_training"])
        seed_info = set_deterministic_seed(42)
        self.assertEqual(seed_info["seed"], 42)

    def test_dense_instance_head_cap_and_checkpoint_manager(self):
        class DummyHead:
            def __init__(self):
                self.max_det = 300
                self.end2end = True

        class DummyModel:
            def __init__(self):
                self.head = DummyHead()

            def modules(self):
                return [self, self.head]

        rep = apply_head_max_det(DummyModel(), 1000)
        self.assertEqual(rep["requested_max_det"], 1000)
        self.assertEqual(rep["heads_updated"][0]["prev_max_det"], 300)
        self.assertEqual(rep["heads_updated"][0]["new_max_det"], 1000)

        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run_e01"
            drive_dir = Path(tmp) / "drive_backup"
            mgr = CheckpointManager(run_dir)
            self.assertIsNone(mgr.find_resume_checkpoint())
            mgr.weights_dir.mkdir(parents=True)
            mgr.last_pt.write_bytes(b"dummy-last-weights")
            mgr.best_pt.write_bytes(b"dummy-best-weights")
            self.assertEqual(mgr.find_resume_checkpoint(), mgr.last_pt)
            state = mgr.record_checkpoint_state("E01", "completed")
            self.assertIsNotNone(state["last_pt_sha256"])
            self.assertIsNotNone(state["best_pt_sha256"])
            copied = mgr.mirror_to_drive(drive_dir)
            self.assertEqual(len(copied), 3)

    def test_polygon_extraction_and_empty_handling(self):
        empty_res = SimpleNamespace(boxes=_FakeTensor(np.zeros((0, 4))), masks=None)
        self.assertEqual(extract_detections_from_ultralytics_result(empty_res), [])

        # Mock non-empty result with tile offset
        boxes = _FakeBoxes(
            xyxy=[[10.0, 20.0, 30.0, 40.0]],
            conf=[0.88],
            cls=[0.0],
        )
        masks = SimpleNamespace(
            xy=[np.array([[10.0, 20.0], [30.0, 20.0], [30.0, 40.0], [10.0, 40.0]])]
        )
        res = SimpleNamespace(boxes=boxes, masks=masks)
        dets = extract_detections_from_ultralytics_result(res, offset_x=100.0, offset_y=200.0, gsd_m_per_px=0.5)
        self.assertEqual(len(dets), 1)
        self.assertEqual(dets[0]["bbox"], [110.0, 220.0, 130.0, 240.0])
        self.assertEqual(dets[0]["polygon"][0], [110.0, 220.0])
        self.assertAlmostEqual(dets[0]["pixel_area"], 400.0)
        self.assertAlmostEqual(dets[0]["area_m2"], 100.0)

    def test_tiled_windows_and_duplicate_merging_preserves_neighbors(self):
        wins = generate_tile_windows(840, 840, tile_size=512, overlap_ratio=0.25)
        self.assertGreaterEqual(len(wins), 4)
        self.assertEqual((wins[0].x0, wins[0].y0), (0, 0))
        self.assertEqual((wins[-1].x1, wins[-1].y1), (840, 840))

        # Two overlapping detections of the SAME boulder + one distinct adjacent boulder
        b1_high = {
            "bbox": [100.0, 100.0, 120.0, 120.0],
            "polygon": [[100, 100], [120, 100], [120, 120], [100, 120]],
            "confidence": 0.92,
        }
        b1_dup = {
            "bbox": [101.0, 101.0, 119.0, 119.0],
            "polygon": [[101, 101], [119, 101], [119, 119], [101, 119]],
            "confidence": 0.78,
        }
        b2_neighbor = {
            "bbox": [121.0, 100.0, 135.0, 114.0],
            "polygon": [[121, 100], [135, 100], [135, 114], [121, 114]],
            "confidence": 0.85,
        }
        kept, stats = deduplicate_detections([b1_high, b1_dup, b2_neighbor])
        self.assertEqual(stats["raw_count"], 3)
        self.assertEqual(stats["suppressed_count"], 1)
        self.assertEqual(len(kept), 2)
        confs = sorted([d["confidence"] for d in kept])
        self.assertEqual(confs, [0.85, 0.92])

    def test_missing_gsd_metadata_and_upscale_honesty(self):
        # Missing GSD must warn and return None metres (never invent metres)
        # 3x3 px square has bbox_max=3.0 px and Feret diagonal ~4.24 px (<5 px band)
        m_no_gsd = measure_boulder_polygon([[0, 0], [3, 0], [3, 3], [0, 3]], gsd_m_per_px=None)
        self.assertIsNone(m_no_gsd.area_m2)
        self.assertIsNotNone(m_no_gsd.warning)
        self.assertFalse(m_no_gsd.above_provisional_5px_band)

        # Upscaling by 2x cannot turn a 3 px native boulder (6 px upscaled) into >=5 px native
        m_upscaled = measure_boulder_polygon([[0, 0], [6, 0], [6, 6], [0, 6]], gsd_m_per_px=0.5, upscale_factor=2.0)
        self.assertAlmostEqual(m_upscaled.bbox_max_dim_px, 3.0)
        self.assertTrue(m_upscaled.native_upscaled)
        self.assertFalse(m_upscaled.above_provisional_5px_band)

        det_limit = summarize_detectability_by_gsd(None)
        self.assertEqual(det_limit["status"], "missing_gsd_metadata")

        ev = evaluate_detections(
            [{"bbox": [0, 0, 10, 10], "polygon": [[0, 0], [10, 0], [10, 10], [0, 10]], "confidence": 0.9}],
            [{"bbox": [0, 0, 10, 10], "polygon": [[0, 0], [10, 0], [10, 10], [0, 10]]}],
            gsd_m_per_px=None,
        )
        self.assertIsNone(ev["recall_by_physical_diameter_m"])
        self.assertTrue(len(ev["warnings"]) > 0)

    def test_u09_refinement_and_benchmark_harness(self):
        dets = [{"bbox": [10 + i * 5, 10, 15 + i * 5, 15], "confidence": 0.25} for i in range(28)]
        rois = select_refinement_regions((500, 500), dets, dense_threshold=20)
        self.assertGreaterEqual(len(rois), 1)
        refined = refine_selected_regions(
            np.zeros((500, 500, 3), dtype=np.uint8),
            rois[:1],
            lambda crop: [{"bbox": [2, 2, 8, 8], "polygon": [[2, 2], [8, 2], [8, 8], [2, 8]], "confidence": 0.7}],
        )
        self.assertEqual(len(refined), 1)

        bench = benchmark_inference_method(
            "dummy_method",
            lambda img: {"detections": [{"bbox": [10, 10, 20, 20], "confidence": 0.8}], "dedup_stats": {"duplicate_rate": 0.0}},
            [np.zeros((64, 64, 3), dtype=np.uint8)],
            [[{"bbox": [10, 10, 20, 20]}]],
            gsd_list=[0.5],
        )
        self.assertEqual(bench["mean_recall"], 1.0)

    def test_checkpoint_agnostic_detector_profiles_and_exp_c_fallback(self):
        from ml.inference.engine import DEFAULT_FALLBACK_CHECKPOINT, INFERENCE_PROFILES, LunarBoulderDetector, get_inference_profile

        root = get_repo_root()
        for pid in ("quick_scan", "precision_scan", "regional_scan"):
            prof = get_inference_profile(pid)
            self.assertFalse(prof.scientifically_optimized)
        self.assertEqual(set(INFERENCE_PROFILES.keys()), {"quick_scan", "precision_scan", "regional_scan"})

        # Test EXP-C fallback path + quick/regional profiles cleanly on synthetic array
        ckpt = root / DEFAULT_FALLBACK_CHECKPOINT
        self.assertTrue(ckpt.is_file(), f"Missing EXP-C fallback checkpoint: {ckpt}")
        det = LunarBoulderDetector(repo_root=root, device="cpu", max_det=1000)
        syn = np.full((256, 256, 3), 90, dtype=np.uint8)
        out = det.predict(syn, profile="quick_scan", gsd_m_per_px=0.5)
        self.assertEqual(out["model_id"], "lunaris-v3-exp-c-yolo26s-seg")
        self.assertFalse(out["scientifically_optimized"])
        self.assertEqual(out["profile"]["profile_id"], "quick_scan")

        # Substitute alternative checkpoint path seamlessly without redesigning caller
        smoke_ckpt = root / "ml/runs/E00_smoke_test_yolo26n/weights/best.pt"
        if smoke_ckpt.is_file():
            alt_det = LunarBoulderDetector(checkpoint_path=smoke_ckpt, repo_root=root, model_id="alt-smoke")
            alt_out = alt_det.predict(syn, profile="regional_scan", gsd_m_per_px=0.5)
            self.assertEqual(alt_out["model_id"], "alt-smoke")
            self.assertEqual(alt_out["profile"]["profile_id"], "regional_scan")


if __name__ == "__main__":
    unittest.main()
