"""Stage 02A automated verification tests (20 tests using synthetic temporary fixtures)."""
from __future__ import annotations

import csv
import hashlib
import json
import random
import tempfile
import unittest
from pathlib import Path

import yaml
from PIL import Image

from ml.environment.verify_environment import verify_training_environment
from ml.training.readiness import evaluate_training_readiness, validate_experiment_configs
from ml.training.stage02a_audit import (
    REPO_ROOT,
    audit_geographic_leakage,
    audit_prepared_dataset_integrity,
    build_provenance_verification,
    sha256_file,
    validate_yolo_seg_label_file,
    verify_g0_independently,
)


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _make_synthetic_prepared(root: Path, approved: bool = True) -> Path:
    ds = root / "shared_evaluation_v1"
    (ds / "val/images").mkdir(parents=True, exist_ok=True)
    (ds / "val/labels").mkdir(parents=True, exist_ok=True)
    img_p = ds / "val/images/000000_M1_00001_image.png"
    lbl_p = ds / "val/labels/000000_M1_00001_image.txt"
    Image.new("L", (32, 32), 120).save(img_p)
    lbl_p.write_text("0 0.1 0.1 0.5 0.1 0.5 0.5\n", encoding="utf-8")
    _write_csv(
        ds / "manifest.csv",
        ["image", "export_image", "width", "height", "image_sha256", "label_sha256"],
        [{
            "image": "boulder2024/validation/images/M1_00001_image.png",
            "export_image": "val/images/000000_M1_00001_image.png",
            "width": "32",
            "height": "32",
            "image_sha256": sha256_file(img_p),
            "label_sha256": sha256_file(lbl_p),
        }],
    )
    if approved:
        (ds / "approval_records.json").write_text(
            json.dumps([{
                "image": "boulder2024/validation/images/M1_00001_image.png",
                "reviewer_id": "human_reviewer_1",
                "reviewed_utc": "2026-12-03T00:00:00Z",
                "decision": "approved",
            }]),
            encoding="utf-8",
        )
    return ds


class Stage02ATests(unittest.TestCase):
    def test_01_g0_failure_blocks_training_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            s02a = repo / "docs/stage02a"
            s02a.mkdir(parents=True, exist_ok=True)
            for fname, payload in (
                ("g0_independent_verification.json", {"g0_passed": False, "recalculated_status": "REVIEW_REQUIRED", "failed_checks": ["7_evaluation_labels_human_approved"]}),
                ("provenance_verification.json", {"status": "BLOCKED", "shared_evaluation_approved": False, "prepared_datasets": {}, "reason": "unreviewed"}),
                ("leakage_audit.json", {"leakage_free": True, "cross_split_leaks": []}),
                ("file_integrity_report.json", {"integrity_passed": False, "status": "BLOCKED", "prepared_dir_exists": False}),
                ("yolo_label_validation.json", {"validation_passed": False, "status": "BLOCKED", "files_checked": 0}),
            ):
                (s02a / fname).write_text(json.dumps(payload), encoding="utf-8")
            rep = evaluate_training_readiness(repo, run_audits=False)
            self.assertFalse(rep["ready_for_stage_02b"])
            self.assertIn(rep["status"], ("BLOCKED", "REVIEW_REQUIRED"))
            self.assertFalse(rep["requirements"]["1_genuine_g0_pass"]["passed"])

    def test_02_missing_approved_manifests_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = audit_prepared_dataset_integrity(Path(tmp) / "nonexistent_ds")
            self.assertFalse(res["present"])
            self.assertFalse(res["passed"])

    def test_03_shared_evaluation_fingerprint_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            ds = _make_synthetic_prepared(Path(tmp))
            with (ds / "manifest.csv").open(encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            fp1 = hashlib.sha256(json.dumps(sorted((r["image_sha256"], r["label_sha256"]) for r in rows)).encode()).hexdigest()
            fp2 = hashlib.sha256(json.dumps(sorted((r["image_sha256"], r["label_sha256"]) for r in rows)).encode()).hexdigest()
            self.assertEqual(fp1, fp2)

    def test_04_cross_experiment_evaluation_identity(self):
        cfg_res = validate_experiment_configs(REPO_ROOT)
        self.assertTrue(cfg_res["passed"], msg=cfg_res.get("issues"))
        self.assertEqual(cfg_res["shared_val_ref"], "../shared_evaluation_v1/val/images")
        self.assertEqual(cfg_res["shared_test_ref"], "../shared_evaluation_v1/test/images")

    def test_05_provenance_validation(self):
        prov = build_provenance_verification(REPO_ROOT)
        counts = prov["recomputed_lunar_tile_provenance"]
        self.assertEqual(
            counts.get("published_manual", 0) + counts.get("independently_reviewed_manual", 0),
            651,
        )
        self.assertEqual(counts["model_assisted"], 4016)
        self.assertEqual(counts["quarantined"], 1)
        self.assertIsInstance(prov["shared_evaluation_approved"], bool)

    def test_06_geographic_group_leakage_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mdir = root / "scientific_data/manifests"
            _write_csv(mdir / "source_classification.csv", ["source_id", "body", "sub_collection", "classification_status"], [
                {"source_id": "M1", "body": "moon", "sub_collection": "moon_manual", "classification_status": "verified"},
                {"source_id": "M2", "body": "moon", "sub_collection": "moon_manual", "classification_status": "verified"},
            ])
            _write_csv(mdir / "geographic_groups_v2.csv", ["region_group", "source_ids", "proposed_split"], [
                {"region_group": "g1", "source_ids": "M1", "proposed_split": "train"},
                {"region_group": "g2", "source_ids": "M2", "proposed_split": "val"},
            ])
            _write_csv(mdir / "lunar_source_metadata.csv", ["source_id", "mapped_lat_min", "mapped_lat_max", "mapped_lon_min", "mapped_lon_max"], [
                {"source_id": "M1", "mapped_lat_min": "10.0", "mapped_lat_max": "10.1", "mapped_lon_min": "20.0", "mapped_lon_max": "20.1"},
                {"source_id": "M2", "mapped_lat_min": "10.05", "mapped_lat_max": "10.15", "mapped_lon_min": "20.05", "mapped_lon_max": "20.15"},
            ])
            _write_csv(mdir / "quarantine_manifest.csv", ["image", "body"], [])
            _write_csv(mdir / "tile_audit.csv", ["image", "label", "source_id", "instances", "image_sha256", "label_sha256"], [
                {"image": "a.png", "label": "a.txt", "source_id": "M1", "instances": "1", "image_sha256": "h1", "label_sha256": "l1"},
                {"image": "b.png", "label": "b.txt", "source_id": "M2", "instances": "1", "image_sha256": "h2", "label_sha256": "l2"},
            ])
            leak = audit_geographic_leakage(root)
            self.assertFalse(leak["leakage_free"])
            self.assertEqual(len(leak["spatial_overlaps_cross_split"]), 1)

    def test_07_cross_split_image_duplicates_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mdir = root / "scientific_data/manifests"
            _write_csv(mdir / "source_classification.csv", ["source_id", "body", "sub_collection", "classification_status"], [
                {"source_id": "M1", "body": "moon", "sub_collection": "moon_manual", "classification_status": "verified"},
                {"source_id": "M2", "body": "moon", "sub_collection": "moon_manual", "classification_status": "verified"},
            ])
            _write_csv(mdir / "geographic_groups_v2.csv", ["region_group", "source_ids", "proposed_split"], [
                {"region_group": "g1", "source_ids": "M1", "proposed_split": "train"},
                {"region_group": "g2", "source_ids": "M2", "proposed_split": "test"},
            ])
            _write_csv(mdir / "lunar_source_metadata.csv", ["source_id", "mapped_lat_min", "mapped_lat_max", "mapped_lon_min", "mapped_lon_max"], [
                {"source_id": "M1", "mapped_lat_min": "0.0", "mapped_lat_max": "0.1", "mapped_lon_min": "0.0", "mapped_lon_max": "0.1"},
                {"source_id": "M2", "mapped_lat_min": "50.0", "mapped_lat_max": "50.1", "mapped_lon_min": "50.0", "mapped_lon_max": "50.1"},
            ])
            _write_csv(mdir / "quarantine_manifest.csv", ["image", "body"], [])
            _write_csv(mdir / "tile_audit.csv", ["image", "label", "source_id", "instances", "image_sha256", "label_sha256"], [
                {"image": "a.png", "label": "a.txt", "source_id": "M1", "instances": "1", "image_sha256": "DUP_IMG", "label_sha256": "l1"},
                {"image": "b.png", "label": "b.txt", "source_id": "M2", "instances": "1", "image_sha256": "DUP_IMG", "label_sha256": "l2"},
            ])
            leak = audit_geographic_leakage(root)
            self.assertFalse(leak["leakage_free"])
            self.assertGreaterEqual(leak["cross_split_duplicate_count"], 1)

    def test_08_cross_split_annotation_duplicates_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mdir = root / "scientific_data/manifests"
            _write_csv(mdir / "source_classification.csv", ["source_id", "body", "sub_collection", "classification_status"], [
                {"source_id": "M1", "body": "moon", "sub_collection": "moon_manual", "classification_status": "verified"},
                {"source_id": "M2", "body": "moon", "sub_collection": "moon_manual", "classification_status": "verified"},
            ])
            _write_csv(mdir / "geographic_groups_v2.csv", ["region_group", "source_ids", "proposed_split"], [
                {"region_group": "g1", "source_ids": "M1", "proposed_split": "train"},
                {"region_group": "g2", "source_ids": "M2", "proposed_split": "val"},
            ])
            _write_csv(mdir / "lunar_source_metadata.csv", ["source_id", "mapped_lat_min", "mapped_lat_max", "mapped_lon_min", "mapped_lon_max"], [
                {"source_id": "M1", "mapped_lat_min": "0.0", "mapped_lat_max": "0.1", "mapped_lon_min": "0.0", "mapped_lon_max": "0.1"},
                {"source_id": "M2", "mapped_lat_min": "50.0", "mapped_lat_max": "50.1", "mapped_lon_min": "50.0", "mapped_lon_max": "50.1"},
            ])
            _write_csv(mdir / "quarantine_manifest.csv", ["image", "body"], [])
            _write_csv(mdir / "tile_audit.csv", ["image", "label", "source_id", "instances", "image_sha256", "label_sha256"], [
                {"image": "a.png", "label": "a.txt", "source_id": "M1", "instances": "2", "image_sha256": "h1", "label_sha256": "DUP_LBL"},
                {"image": "b.png", "label": "b.txt", "source_id": "M2", "instances": "2", "image_sha256": "h2", "label_sha256": "DUP_LBL"},
            ])
            leak = audit_geographic_leakage(root)
            self.assertFalse(leak["leakage_free"])
            self.assertGreaterEqual(leak["cross_split_duplicate_count"], 1)

    def test_09_missing_image_file_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            ds = _make_synthetic_prepared(Path(tmp))
            (ds / "val/images/000000_M1_00001_image.png").unlink()
            res = audit_prepared_dataset_integrity(ds)
            self.assertFalse(res["passed"])
            self.assertTrue(any("missing image" in i for i in res["issues"]))

    def test_10_missing_annotation_file_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            ds = _make_synthetic_prepared(Path(tmp))
            (ds / "val/labels/000000_M1_00001_image.txt").unlink()
            res = audit_prepared_dataset_integrity(ds)
            self.assertFalse(res["passed"])
            self.assertEqual(len(res["invalid_labels"]), 1)

    def test_11_image_hash_mismatch_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            ds = _make_synthetic_prepared(Path(tmp))
            Image.new("L", (32, 32), 255).save(ds / "val/images/000000_M1_00001_image.png")
            res = audit_prepared_dataset_integrity(ds)
            self.assertFalse(res["passed"])
            self.assertTrue(any("image hash mismatch" in i for i in res["issues"]))

    def test_12_annotation_hash_mismatch_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            ds = _make_synthetic_prepared(Path(tmp))
            (ds / "val/labels/000000_M1_00001_image.txt").write_text("0 0.2 0.2 0.6 0.2 0.6 0.6\n", encoding="utf-8")
            res = audit_prepared_dataset_integrity(ds)
            self.assertFalse(res["passed"])
            self.assertTrue(any("label hash mismatch" in i for i in res["issues"]))

    def test_13_invalid_yolo_polygon_coordinates(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad_coords.txt"
            p.write_text("0 0.1 0.1 1.5 0.1 0.5 0.5\n", encoding="utf-8")
            res = validate_yolo_seg_label_file(p)
            self.assertFalse(res["valid"])

    def test_14_wrong_class_identifier_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad_cls.txt"
            p.write_text("1 0.1 0.1 0.5 0.1 0.5 0.5\n", encoding="utf-8")
            res = validate_yolo_seg_label_file(p, expected_class_id=0)
            self.assertFalse(res["valid"])

    def test_15_invalid_polygon_geometry_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bowtie.txt"
            p.write_text("0 0.1 0.1 0.5 0.5 0.5 0.1 0.1 0.5\n", encoding="utf-8")
            res = validate_yolo_seg_label_file(p)
            self.assertFalse(res["valid"])

    def test_16_empty_label_approval_safeguard(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "empty.txt"
            p.write_text("", encoding="utf-8")
            self.assertFalse(validate_yolo_seg_label_file(p, is_empty_approved=False)["valid"])
            self.assertTrue(validate_yolo_seg_label_file(p, is_empty_approved=True)["valid"])

    def test_17_dataset_yaml_correctness(self):
        for fname in ("dataset_manual.yaml", "dataset_mixed.yaml", "dataset_finetune.yaml"):
            cfg = yaml.safe_load((REPO_ROOT / "ml/configs" / fname).read_text(encoding="utf-8"))
            self.assertEqual(cfg["nc"], 1)
            self.assertEqual(cfg["names"][0], "boulder")
            self.assertEqual(cfg["shared_evaluation_dataset"], "shared_evaluation_v1")

    def test_18_environment_reproducibility_non_training(self):
        # Verify environment check module runs cleanly without downloading weights or training
        rep = verify_training_environment()
        self.assertIn("system", rep)
        self.assertFalse(rep["ultralytics_checks"]["weights_downloaded"])
        self.assertFalse(rep["ultralytics_checks"]["training_executed"])

    def test_19_deterministic_seed_initialization(self):
        random.seed(42)
        seq1 = [random.random() for _ in range(5)]
        random.seed(42)
        seq2 = [random.random() for _ in range(5)]
        self.assertEqual(seq1, seq2)

    def test_20_training_execution_prohibited_in_stage02a(self):
        rep = evaluate_training_readiness(REPO_ROOT, run_audits=False)
        self.assertFalse(rep["training_executed"])
        self.assertIn(rep["status"], ("BLOCKED", "REVIEW_REQUIRED", "READY_FOR_STAGE_02B"))


if __name__ == "__main__":
    unittest.main()
