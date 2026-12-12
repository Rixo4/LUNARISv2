"""Provenance capture, checksum verification, and experiment artifact logging."""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ml.utils.env import detect_installed_ml_packages, get_repo_root


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def git_revision(repo_root: Path | None = None) -> dict[str, Any]:
    root = repo_root or get_repo_root()
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
        )
        dirty = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return {
            "commit": commit.stdout.strip() if commit.returncode == 0 else None,
            "dirty": bool(dirty.stdout.strip()) if dirty.returncode == 0 else None,
        }
    except Exception:
        return {"commit": None, "dirty": None}


def build_run_provenance(
    experiment_id: str,
    config: dict[str, Any],
    dataset_files: list[Path] | None = None,
    weights_path: Path | None = None,
    metrics: dict[str, Any] | None = None,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Create a complete provenance record for any training or evaluation run."""
    root = repo_root or get_repo_root()
    checksums: dict[str, str] = {}
    for p in dataset_files or []:
        if p.is_file():
            try:
                key = p.resolve().relative_to(root.resolve()).as_posix()
            except ValueError:
                key = p.as_posix()
            checksums[key] = file_sha256(p)

    weight_hash = file_sha256(weights_path) if weights_path and weights_path.is_file() else None

    return {
        "experiment_id": experiment_id,
        "recorded_utc": datetime.now(timezone.utc).isoformat(),
        "git": git_revision(root),
        "packages": detect_installed_ml_packages(),
        "config": config,
        "weights_path": str(weights_path.as_posix()) if weights_path else None,
        "weights_sha256": weight_hash,
        "artifact_checksums": checksums,
        "metrics": metrics or {},
    }


def write_provenance(output_path: Path, payload: dict[str, Any]) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return output_path
