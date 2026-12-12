"""Automated tests for integrated Stage 02 registry, track readiness, and Colab bundle."""
from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from ml.training.colab_bundle import build_colab_bundle, verify_unpacked_bundle
from ml.training.colab_preflight import evaluate_track_readiness, run_preflight, verify_g0_gate
from ml.training.experiment_runner import (
    load_experiment_bundle,
    load_experiment_registry,
    resolve_portable_data_yaml,
    run_experiment,
)
from ml.utils.env import get_repo_root


class Stage02RegistryColabTests(unittest.TestCase):
    def test_e00_to_e12_registry_and_configs_valid(self):
        root = get_repo_root()
        reg = load_experiment_registry(root)
        self.assertEqual(reg.get("primary_baseline_experiment"), "E01")
        for i in range(13):
            eid = f"E{i:02d}"
            self.assertIn(eid, reg["experiments"])
            bundle = load_experiment_bundle(eid, root)
            self.assertEqual(bundle["experiment"]["experiment_id"], eid)

    def test_track_readiness_and_g0_alignment(self):
        """Verify colab_preflight accurately reads teammate's G0 manifests and coldspot isolation."""
        root = get_repo_root()
        tracks = evaluate_track_readiness(root)
        self.assertIn("manual_only", tracks)
        self.assertIn("mixed_provenance", tracks)
        gate_exp_a = verify_g0_gate(root, dataset_key="EXP-A")
        self.assertTrue(gate_exp_a["g0_passed"])
        self.assertTrue(gate_exp_a["leakage_free"])
        self.assertEqual(gate_exp_a["coldspots_in_eval_splits"], 0)
        # Note: in a fresh clone without git-ignored prepared/, dataset_export_exists is False
        pf_e01 = run_preflight("E01", repo_root=root)
        self.assertIn(
            pf_e01["status"],
            ("SCIENTIFIC_REVIEW_REQUIRED", "GPU_ENVIRONMENT_REQUIRED", "READY_FOR_TRAINING"),
        )

    def test_colab_bundle_exclusions_and_integrity(self):
        root = get_repo_root()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            out_zip = tmp_dir / "bundle.zip"
            rep_path = tmp_dir / "bundle_manifest.json"
            summary = build_colab_bundle(repo_root=root, output_zip=out_zip, manifest_report_path=rep_path)
            self.assertTrue(out_zip.is_file())
            self.assertGreater(summary["file_count"], 10)

            with zipfile.ZipFile(out_zip, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("bundle_manifest.json", names)
                self.assertIn("ml/requirements-colab.txt", names)
                self.assertIn("ml/notebooks/LUNARIS_Stage02_Training.ipynb", names)
                for forbidden in (".venv", ".venv-ml", ".venv-train", ".env", "requirements-lock.txt", "downloads/", "extracted/", "yolo26n-seg.pt"):
                    self.assertFalse(any(forbidden in n for n in names), f"Forbidden file leaked into bundle: {forbidden}")

                unpack_dir = tmp_dir / "unpacked"
                zf.extractall(unpack_dir)

            check = verify_unpacked_bundle(unpack_dir)
            self.assertTrue(check["valid"])
            self.assertEqual(check["missing"], [])
            self.assertEqual(check["mismatches"], [])

    def test_colab_notebook_structure_and_gpu_reqs(self):
        root = get_repo_root()
        nb_path = root / "ml" / "notebooks" / "LUNARIS_Stage02_Training.ipynb"
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        self.assertEqual(nb["nbformat"], 4)
        all_src = "\n".join("".join(c.get("source", [])) for c in nb["cells"])
        self.assertIn("ml/requirements-colab.txt", all_src)
        self.assertNotIn("C:\\", all_src)
        self.assertNotIn("pip install -r ml/requirements-lock.txt", all_src)

    def test_portable_data_yaml_and_optional_adapter_guard(self):
        root = get_repo_root()
        with tempfile.TemporaryDirectory() as tmp:
            ds_dir = Path(tmp) / "lunar_manual_v1"
            out_dir = Path(tmp) / "run"
            ds_dir.mkdir(parents=True)
            orig_yaml = ds_dir / "data.yaml"
            orig_yaml.write_text(
                json.dumps({"path": "C:/OLD/WINDOWS/PATH", "train": "train/images", "val": "val/images", "names": {0: "boulder"}}),
                encoding="utf-8",
            )
            resolved = resolve_portable_data_yaml(orig_yaml, out_dir)
            resolved_cfg = json.loads(resolved.read_text(encoding="utf-8"))
            self.assertEqual(resolved_cfg["path"], ds_dir.resolve().as_posix())
            self.assertIn("C:/OLD/WINDOWS/PATH", orig_yaml.read_text(encoding="utf-8"))

        with self.assertRaises(NotImplementedError):
            run_experiment("E11", repo_root=root)


if __name__ == "__main__":
    unittest.main()
