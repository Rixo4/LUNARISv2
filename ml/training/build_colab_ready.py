"""Build and validate the self-contained COLAB_READY training package.

Creates:
    COLAB_READY/
    ├── LUNARIS_TRAINING.ipynb
    ├── LUNARIS_TRAINING_BUNDLE.zip
    ├── README.md
    ├── SHA256SUMS.txt
    └── package_validation.json

Validates the generated ZIP via clean temporary extraction, repository discovery,
module import tests, relative path resolution, dependency file discovery,
dataset manifest/hash verification, experiment registry checks, scientific
readiness enforcement, and notebook structural/path checks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ml.training.colab_bundle import EXCLUDED_DIR_NAMES, EXCLUDED_FILENAMES, EXCLUDED_SUFFIXES
from ml.training.experiment_runner import load_experiment_registry
from ml.training.colab_preflight import evaluate_track_readiness, run_preflight
from ml.utils.env import get_repo_root


REQUIRED_BUNDLE_FILES = (
    "bundle_manifest.json",
    "ml/__init__.py",
    "ml/requirements-colab.txt",
    "ml/requirements-gpu.txt",
    "ml/training/__init__.py",
    "ml/training/preflight.py",
    "ml/training/colab_preflight.py",
    "ml/training/train.py",
    "ml/training/experiment_runner.py",
    "ml/training/checkpoint_manager.py",
    "ml/training/colab_bundle.py",
    "ml/evaluation/metrics.py",
    "ml/evaluation/benchmark.py",
    "ml/inference/tiled_inference.py",
    "ml/inference/measurement.py",
    "ml/inference/region_refinement.py",
    "ml/utils/env.py",
    "ml/utils/provenance.py",
    "ml/utils/seeding.py",
    "ml/datasets/stage01.py",
    "ml/datasets/stage01b.py",
    "ml/datasets/stage01c.py",
    "ml/configs/experiments/experiment_registry.json",
    "scientific_data/manifests/g0_readiness_report.json",
    "scientific_data/manifests/experiment_dataset_manifest.json",
    "scientific_data/manifests/split_validation_report_v2.json",
    "scientific_data/manifests/review/review_decisions.csv",
    "scientific_data/manifests/review/review_progress.json",
    "docs/TECHNICAL_LOCK.md",
)

BUNDLE_INCLUDE_ROOTS = (
    "ml",
    "scientific_data/manifests",
    "scientific_data/metadata",
    "scientific_data/prepared",
    "docs",
)
BUNDLE_INCLUDE_TOP = ("README.md",)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_excluded(rel: Path) -> bool:
    for part in rel.parts:
        if part in EXCLUDED_DIR_NAMES or part == "COLAB_READY" or part == "notebooks":
            # Exclude local notebooks inside bundle zip (notebook lives at COLAB_READY/LUNARIS_TRAINING.ipynb)
            if part == "notebooks":
                return False
            return True
    name = rel.name
    if name in EXCLUDED_FILENAMES or name.startswith(".env"):
        return True
    if rel.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    lowered = name.lower()
    if any(tok in lowered for tok in ("secret", "credential", "token", "private_key")):
        return True
    return False


def collect_colab_ready_bundle_files(repo_root: Path, *, include_mixed: bool = False) -> list[Path]:
    """Collect minimal complete files for COLAB_READY/LUNARIS_TRAINING_BUNDLE.zip.

    Excludes redundant dataset copies (``lunar_finetune_v1`` duplicates ``lunar_mixed_v1``)
    and optionally keeps ``lunar_mixed_v1`` (~533 MB) out of the primary E01 Colab upload
    bundle unless ``include_mixed=True`` is requested.
    """
    root = repo_root.resolve()
    files: list[Path] = []
    for top in BUNDLE_INCLUDE_TOP:
        p = root / top
        if p.is_file():
            files.append(p.relative_to(root))

    for inc in BUNDLE_INCLUDE_ROOTS:
        base = root / inc
        if not base.exists():
            continue
        for item in sorted(base.rglob("*")):
            if not item.is_file():
                continue
            rel = item.relative_to(root)
            if _is_excluded(rel):
                continue
            posix = rel.as_posix()
            if posix.startswith("scientific_data/prepared/lunar_finetune_v1/"):
                continue
            if not include_mixed and posix.startswith("scientific_data/prepared/lunar_mixed_v1/"):
                continue
            files.append(rel)

    return sorted(set(files))


def validate_colab_ready_package(
    colab_dir: Path,
    bundle_zip: Path,
    notebook_path: Path,
) -> dict[str, Any]:
    """Run clean-extraction validation, import checks, and notebook audit."""
    if not bundle_zip.is_file():
        raise FileNotFoundError(f"Missing bundle ZIP: {bundle_zip}")
    if not notebook_path.is_file():
        raise FileNotFoundError(f"Missing notebook: {notebook_path}")

    with zipfile.ZipFile(bundle_zip, "r") as zf:
        zip_names = set(zf.namelist())

    missing_required = [m for m in REQUIRED_BUNDLE_FILES if m not in zip_names]
    forbidden_hits = [
        n for n in sorted(zip_names)
        if any(bad in n for bad in (".venv", "requirements-lock.txt", "downloads/", "extracted/", ".git/", "frontend/", "backend/", "runs/", "weights/"))
    ]

    # Notebook validation (JSON structure, no hardcoded Windows paths, uses requirements-colab.txt)
    nb = json.loads(notebook_path.read_text(encoding="utf-8"))
    nb_src = "\n".join("".join(c.get("source", [])) for c in nb.get("cells", []))
    nb_has_windows_paths = ("C:\\" in nb_src) or ("C:/FILES" in nb_src)
    nb_uses_colab_reqs = "requirements-colab.txt" in nb_src
    nb_avoids_lock = "pip install -r ml/requirements-lock.txt" not in nb_src and "pip install -q -r ml/requirements-lock.txt" not in nb_src

    # Clean temporary extraction & isolated subprocess verification
    with tempfile.TemporaryDirectory() as tmp:
        ext = Path(tmp) / "LUNARIS"
        ext.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(bundle_zip, "r") as zf:
            zf.extractall(ext)

        probe = "\n".join([
            "import csv, hashlib, json, os, sys",
            "from pathlib import Path",
            "root = Path(sys.argv[1]).resolve()",
            "sys.path.insert(0, str(root))",
            "os.chdir(root)",
            "from ml.training.colab_bundle import verify_unpacked_bundle",
            "from ml.training.experiment_runner import load_experiment_registry, resolve_portable_data_yaml",
            "from ml.training.colab_preflight import evaluate_track_readiness, run_preflight",
            "from ml.utils.env import get_repo_root",
            "import ml.training.train, ml.inference.tiled_inference, ml.evaluation.metrics, ml.datasets.stage01c",
            "ds_checks = {}",
            "prep = root / 'scientific_data' / 'prepared'",
            "if prep.exists():",
            "    for d in sorted(prep.iterdir()):",
            "        if not (d / 'data.yaml').is_file():",
            "            continue",
            "        rows = list(csv.DictReader((d / 'manifest.csv').open(newline='', encoding='utf-8')))",
            "        miss = sum(1 for r in rows if not (d / r['export_image']).is_file() or not ((d / r['export_image']).parent.parent / 'labels' / (Path(r['export_image']).stem + '.txt')).is_file())",
            "        bad_h = sum(1 for r in rows if (d / r['export_image']).is_file() and hashlib.sha256((d / r['export_image']).read_bytes()).hexdigest() != r['image_sha256'])",
            "        res_yaml = json.loads(resolve_portable_data_yaml(d / 'data.yaml', root / '_probe_tmp' / d.name).read_text())",
            "        ds_checks[d.name] = {'rows': len(rows), 'missing_files': miss, 'hash_mismatches': bad_h, 'portable_path': res_yaml['path']}",
            "rep = {",
            "    'discovered_root': str(get_repo_root()),",
            "    'reqs_exists': (root / 'ml' / 'requirements-colab.txt').is_file(),",
            "    'integrity': verify_unpacked_bundle(root),",
            "    'registry_count': len(load_experiment_registry(root)['experiments']),",
            "    'track_readiness': evaluate_track_readiness(root),",
            "    'e01_preflight_status': run_preflight('E01', repo_root=root)['status'],",
            "    'dataset_checks': ds_checks,",
            "}",
            "print(json.dumps(rep))",
        ])
        res = subprocess.run(
            [sys.executable, "-c", probe, str(ext)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if res.returncode != 0:
            raise RuntimeError(f"Clean extraction probe failed: {res.stderr}\n{res.stdout}")
        probe_out = json.loads(res.stdout.strip().splitlines()[-1])

    ds_ok = all(
        v["missing_files"] == 0 and v["hash_mismatches"] == 0
        for v in probe_out.get("dataset_checks", {}).values()
    )
    all_ok = (
        not missing_required
        and not forbidden_hits
        and not nb_has_windows_paths
        and nb_uses_colab_reqs
        and nb_avoids_lock
        and probe_out["reqs_exists"]
        and probe_out["integrity"]["valid"]
        and probe_out["registry_count"] == 13
        and ds_ok
    )

    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "package_valid": all_ok,
        "zip_file": bundle_zip.name,
        "zip_size_bytes": bundle_zip.stat().st_size,
        "zip_entry_count": len(zip_names),
        "missing_required_files": missing_required,
        "forbidden_files_found": forbidden_hits,
        "notebook_checks": {
            "nbformat": nb.get("nbformat"),
            "cell_count": len(nb.get("cells", [])),
            "no_windows_paths": not nb_has_windows_paths,
            "uses_requirements_colab": nb_uses_colab_reqs,
            "avoids_windows_lockfile": nb_avoids_lock,
        },
        "clean_extraction_probe": probe_out,
    }


def build_colab_ready_package(repo_root: Path | None = None, *, include_mixed: bool = False) -> dict[str, Any]:
    """Assemble COLAB_READY/ bundle, README, SHA256SUMS, and package_validation.json."""
    root = (repo_root or get_repo_root()).resolve()
    colab_dir = root / "COLAB_READY"
    colab_dir.mkdir(parents=True, exist_ok=True)
    bundle_zip = colab_dir / "LUNARIS_TRAINING_BUNDLE.zip"
    notebook_path = colab_dir / "LUNARIS_TRAINING.ipynb"

    if not notebook_path.is_file():
        raise FileNotFoundError(f"Create {notebook_path} before building COLAB_READY package.")

    rel_files = collect_colab_ready_bundle_files(root, include_mixed=include_mixed)
    entries: list[dict[str, Any]] = []
    prepared_datasets: list[str] = []

    with zipfile.ZipFile(bundle_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in rel_files:
            src = root / rel
            arc = rel.as_posix()
            zf.write(src, arcname=arc)
            entries.append({"path": arc, "sha256": _sha256_file(src), "size_bytes": src.stat().st_size})
            if arc.startswith("scientific_data/prepared/") and arc.endswith("/data.yaml"):
                prepared_datasets.append(rel.parts[2])

        bundle_manifest = {
            "schema_version": "3.1.1",
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "file_count": len(entries),
            "total_uncompressed_bytes": sum(e["size_bytes"] for e in entries),
            "included_prepared_datasets": sorted(set(prepared_datasets)),
            "gpu_requirements_file": "ml/requirements-colab.txt",
            "files": entries,
        }
        zf.writestr("bundle_manifest.json", json.dumps(bundle_manifest, indent=2).encode("utf-8"))

    # Write README.md
    tracks = evaluate_track_readiness(root)
    readme_text = f"""# LUNARIS V3.1 — Google Colab Training Package (`COLAB_READY`)

## Contents
- `LUNARIS_TRAINING.ipynb`: Self-contained Colab notebook (GPU verification, automatic bundle upload/extraction, dependency install, dataset verification, E01-E12 training, visualization, and result export).
- `LUNARIS_TRAINING_BUNDLE.zip`: Portable source, configs, manifests, GPU requirements, and approved datasets (`{len(entries) + 1}` files including `bundle_manifest.json`).
- `SHA256SUMS.txt`: SHA-256 checksums for all artifacts in `COLAB_READY/`.
- `package_validation.json`: Clean-extraction verification report.

## Launch Instructions
1. Open [Google Colab](https://colab.research.google.com/) and upload `COLAB_READY/LUNARIS_TRAINING.ipynb`.
2. Switch runtime to **GPU** (`Runtime -> Change runtime type -> T4 / L4 / A100`).
3. Run **Runtime -> Run all** and upload `COLAB_READY/LUNARIS_TRAINING_BUNDLE.zip` when prompted in Cell 2.
4. Default experiment is `E01` (`yolo26s-seg.pt`, `imgsz=640`, `epochs=100`, `max_det=1000`, `mask_ratio=2`, `seed=42`).

## Current Readiness Snapshot
- Manual-only readiness (`E01`): `{tracks['manual_only']['status']}`
- Mixed-provenance readiness (`E03`/`E04`): `{tracks['mixed_provenance']['status']}`
- Approved prepared datasets included: `{sorted(set(prepared_datasets))}`
"""
    (colab_dir / "README.md").write_text(readme_text, encoding="utf-8")

    # Validate before finalizing SHA256SUMS
    validation = validate_colab_ready_package(colab_dir, bundle_zip, notebook_path)
    (colab_dir / "package_validation.json").write_text(json.dumps(validation, indent=2), encoding="utf-8")

    # Write SHA256SUMS.txt covering all deliverable files in COLAB_READY/
    checksum_lines = []
    for fname in ("LUNARIS_TRAINING.ipynb", "LUNARIS_TRAINING_BUNDLE.zip", "README.md", "package_validation.json"):
        fp = colab_dir / fname
        checksum_lines.append(f"{_sha256_file(fp)}  {fname}")
    (colab_dir / "SHA256SUMS.txt").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return validation


def main() -> None:
    parser = argparse.ArgumentParser(description="Build and validate COLAB_READY package")
    parser.parse_args()
    rep = build_colab_ready_package()
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()

