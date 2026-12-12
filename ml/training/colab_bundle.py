"""Portable Google Colab training bundle builder and integrity verifier.

Packages required LUNARIS Stage 02 source code, configs, GPU requirements,
manifests, readiness reports, and any approved prepared datasets into a single
portable zip with per-file SHA-256 integrity hashes.

Explicitly excludes:
- Virtual environments (.venv, .venv-geo, .venv-ml)
- Credentials and secret files (.env*, *.key, *.pem)
- Unnecessary raw archives (scientific_data/downloads, scientific_data/extracted, *.zip)
- Local training runs, cached weights, and Windows CPU lockfiles (kept separate)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ml.utils.env import get_repo_root


EXCLUDED_DIR_NAMES = {
    ".git",
    ".venv",
    ".venv-geo",
    ".venv-ml",
    ".pytest_cache",
    "__pycache__",
    "node_modules",
    ".next",
    "downloads",
    "extracted",
    "runs",
    "weights",
    "dist",
    "sample_regions",
}

EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".pt", ".pth", ".onnx", ".zip", ".tif", ".tiff", ".key", ".pem"}
EXCLUDED_FILENAMES = {".env", ".env.local", "requirements-lock.txt", "LUNARIS_AUDIT.zip"}

INCLUDE_ROOTS = (
    "ml",
    "scientific_data/manifests",
    "scientific_data/metadata",
    "scientific_data/prepared",
    "docs",
    "tests",
)
INCLUDE_TOP_FILES = ("README.md",)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_excluded(rel_path: Path) -> bool:
    for part in rel_path.parts:
        if part in EXCLUDED_DIR_NAMES:
            return True
    name = rel_path.name
    if name in EXCLUDED_FILENAMES or name.startswith(".env"):
        return True
    if rel_path.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    lowered = name.lower()
    if any(tok in lowered for tok in ("secret", "credential", "token", "private_key")):
        return True
    return False


def collect_bundle_files(repo_root: Path | None = None, *, include_mixed: bool = False) -> list[Path]:
    """Collect relative paths eligible for the portable Colab training bundle."""
    root = (repo_root or get_repo_root()).resolve()
    files: list[Path] = []

    for top in INCLUDE_TOP_FILES:
        p = root / top
        if p.is_file():
            files.append(p.relative_to(root))

    for inc in INCLUDE_ROOTS:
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


def build_colab_bundle(
    repo_root: Path | None = None,
    output_zip: Path | None = None,
    manifest_report_path: Path | None = None,
) -> dict[str, Any]:
    """Build portable Colab zip bundle + per-file SHA-256 manifest."""
    root = (repo_root or get_repo_root()).resolve()
    out_zip = output_zip or (root / "ml" / "dist" / "lunaris_colab_bundle.zip")
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    report_path = manifest_report_path or (root / "ml" / "reports" / "colab_bundle_manifest.json")

    rel_files = collect_bundle_files(root)
    file_entries: list[dict[str, Any]] = []
    prepared_datasets: list[str] = []

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in rel_files:
            src = root / rel
            arc = rel.as_posix()
            zf.write(src, arcname=arc)
            digest = _sha256_file(src)
            size_b = src.stat().st_size
            file_entries.append({"path": arc, "sha256": digest, "size_bytes": size_b})
            if arc.startswith("scientific_data/prepared/") and arc.endswith("/data.yaml"):
                prepared_datasets.append(rel.parts[2])

        manifest_payload = {
            "schema_version": "3.1.0",
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "file_count": len(file_entries),
            "total_uncompressed_bytes": sum(f["size_bytes"] for f in file_entries),
            "included_prepared_datasets": sorted(set(prepared_datasets)),
            "excluded_patterns": sorted(EXCLUDED_DIR_NAMES),
            "excluded_files": sorted(EXCLUDED_FILENAMES),
            "gpu_requirements_file": "ml/requirements-colab.txt",
            "files": file_entries,
        }
        manifest_bytes = json.dumps(manifest_payload, indent=2).encode("utf-8")
        zf.writestr("bundle_manifest.json", manifest_bytes)

    archive_sha256 = _sha256_file(out_zip)
    sha_file = out_zip.with_suffix(".zip.sha256")
    sha_file.write_text(f"{archive_sha256}  {out_zip.name}\n", encoding="utf-8")

    summary = {
        **manifest_payload,
        "bundle_zip_path": out_zip.relative_to(root).as_posix() if out_zip.is_relative_to(root) else str(out_zip.as_posix()),
        "bundle_zip_size_bytes": out_zip.stat().st_size,
        "bundle_zip_sha256": archive_sha256,
        "bundle_sha256_file": sha_file.relative_to(root).as_posix() if sha_file.is_relative_to(root) else str(sha_file.as_posix()),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def verify_unpacked_bundle(bundle_dir: Path) -> dict[str, Any]:
    """Verify SHA-256 checksums of every file listed in ``bundle_manifest.json``."""
    manifest_path = bundle_dir / "bundle_manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing bundle_manifest.json in {bundle_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    mismatches: list[str] = []
    missing: list[str] = []
    for entry in manifest.get("files", []):
        p = bundle_dir / entry["path"]
        if not p.is_file():
            missing.append(entry["path"])
        elif _sha256_file(p) != entry["sha256"]:
            mismatches.append(entry["path"])
    return {
        "valid": not missing and not mismatches,
        "verified_files": len(manifest.get("files", [])) - len(missing) - len(mismatches),
        "missing": missing,
        "mismatches": mismatches,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build portable LUNARIS Colab training bundle")
    parser.add_argument("--out", type=Path, default=None, help="Output zip path")
    args = parser.parse_args()
    summary = build_colab_bundle(output_zip=args.out)
    print(json.dumps({k: v for k, v in summary.items() if k != "files"}, indent=2))


if __name__ == "__main__":
    main()
