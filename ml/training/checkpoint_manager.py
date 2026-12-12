"""Checkpoint persistence, resumption, and integrity tracking."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ml.utils.provenance import file_sha256


class CheckpointManager:
    """Manage Ultralytics training checkpoints and resumable run metadata."""

    def __init__(self, run_dir: Path) -> None:
        self.run_dir = Path(run_dir)
        self.weights_dir = self.run_dir / "weights"
        self.state_file = self.run_dir / "checkpoint_state.json"

    @property
    def last_pt(self) -> Path:
        return self.weights_dir / "last.pt"

    @property
    def best_pt(self) -> Path:
        return self.weights_dir / "best.pt"

    def find_resume_checkpoint(self) -> Path | None:
        """Return ``last.pt`` if available for training resumption, else None."""
        if self.last_pt.is_file():
            return self.last_pt
        return None

    def find_best_or_last(self) -> Path | None:
        """Return ``best.pt`` if available, falling back to ``last.pt``."""
        if self.best_pt.is_file():
            return self.best_pt
        if self.last_pt.is_file():
            return self.last_pt
        return None

    def record_checkpoint_state(
        self,
        experiment_id: str,
        status: str,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Write checksum-verified checkpoint state JSON into the run directory."""
        self.run_dir.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "experiment_id": experiment_id,
            "updated_utc": datetime.now(timezone.utc).isoformat(),
            "status": status,
            "last_pt": str(self.last_pt.as_posix()) if self.last_pt.is_file() else None,
            "last_pt_sha256": file_sha256(self.last_pt) if self.last_pt.is_file() else None,
            "best_pt": str(self.best_pt.as_posix()) if self.best_pt.is_file() else None,
            "best_pt_sha256": file_sha256(self.best_pt) if self.best_pt.is_file() else None,
        }
        if extra:
            payload.update(extra)
        self.state_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return payload

    def mirror_to_drive(self, external_dir: Path) -> list[str]:
        """Copy checkpoint weights and state to persistent storage (e.g. Google Drive)."""
        external_dir.mkdir(parents=True, exist_ok=True)
        copied: list[str] = []
        for src in (self.last_pt, self.best_pt, self.state_file):
            if src.is_file():
                dst = external_dir / src.name
                shutil.copy2(src, dst)
                copied.append(str(dst.as_posix()))
        return copied
