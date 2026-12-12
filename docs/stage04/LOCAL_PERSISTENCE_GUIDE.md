# Local Persistence, Storage & Restart Recovery Guide

**Database Engine:** SQLite WAL (`PRAGMA journal_mode = WAL; PRAGMA synchronous = NORMAL; PRAGMA foreign_keys = ON`)  
**Default Runtime Root:** `backend/runtime_data/` *(gitignored; override via `LUNARIS_RUNTIME_DATA_DIR`)*

---

## 1. SQLite Schema (`backend/infrastructure/database.py`)

| Table | Purpose |
| --- | --- |
| `models` | Model catalog registry snapshots & SHA-256 metadata |
| `datasets` | Built-in `apollo17` + immutable SHA-256 deduplicated uploaded imagery records |
| `analyses` | Top-level analysis metadata, `execution_state`, `idempotency_key`, `active_revision_id`, `hazard_version`, `config_json`, `manifest_json`, `evidence_json` |
| `revisions` | Append-only human verification revision history (`UNIQUE(analysis_id, revision_id)`) |
| `hazard_versions` | Versioned cached hazard configurations and summary statistics |
| `jobs` | Background job ledger, attempts, heartbeat UTC, `cancel_requested`, result/error JSON |
| `job_events` | Sequential progress log (`seq AUTOINCREMENT`) powering JSON polling & SSE streams |
| `artifacts` | Published GeoTIFF/JSON/GeoJSON/CSV/ZIP registry (`artifact_id`, `sha256`, `storage_key`) |

## 2. Atomic Storage Backend (`backend/infrastructure/storage.py`)

`LocalArtifactStorage` writes every file via temporary staging file + `os.replace(...)` so interrupted writes cannot corrupt existing artifacts, datasets, or snapshots. An abstract `ArtifactStorageBackend` protocol and `R2StorageStub` isolate future cloud object store adoption (Stage 07) behind a single contract.

## 3. Verified Restart Recovery Behavior

Verified over two consecutive live Uvicorn processes on `127.0.0.1:8000` (`scripts/run_stage04_apollo17_e2e.py`) and in `test_stage04_backend.py::test_06_fresh_inference_and_restart_persistence`:
1. Analyses (`apollo17` cached + uploaded Tier-B PNG fresh inference), revisions (`2` revisions), datasets, and exported artifacts survived Process 1 termination intact.
2. Process 2 reconstructed `AnalysisSession` seamlessly on first post-restart `POST /v1/analyses/{id}/hazards/recalculate` (`17.51 s` cold reconstruction -> subsequent warm recalculations `~65 ms`) without rerunning AI inference.
