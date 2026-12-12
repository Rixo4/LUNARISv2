# LUNARIS V3.1 — Stage 04E Model Lifecycle & Calibration Isolation Guide

Module: [`backend/services/model_lifecycle.py`](file:///C:/FILES/LUNARIS/backend/services/model_lifecycle.py) (`ModelLifecycleManager`)

## Key Capabilities Implemented
1. **SHA-256 Checkpoint Integrity Verification:** Before instantiating `LunarBoulderDetector`, `verify_checkpoint_sha256` streams the checkpoint binary and rejects any digest mismatch (`ValueError`), preventing corrupt or tampered weights from loading (`test_e05`).
2. **Lazy Weight Loading & Bounded LRU Cache:** Detectors are keyed by `(model_id, checkpoint_sha256, resolved_device)` inside a thread-safe `OrderedDict` capped at `LUNARIS_MODEL_CACHE_CAPACITY` (default `1` on CPU laptop to constrain memory footprint). Acquiring a second model evicts the least-recently-used detector and releases its PyTorch model reference (`_model = None`).
3. **Explicit Unload & Device Selection:** `_select_device("auto")` picks `"cuda:0"` if `torch.cuda.is_available()` else `"cpu"`. `unload_model(model_id)` drops loaded weights immediately cleanly.
4. **Calibration Isolation Guard:** `assert_calibration_compatible(...)` verifies BOTH `checkpoint_sha256` AND `profile_id` match before allowing a post-hoc confidence calibrator to be applied, preventing Stage 02 calibrators fitted on `EXP-C / quick_scan` from silently applying to `precision_scan`, `regional_scan`, or future `E01`/`E05` weights.
5. **Telemetry Exposure:** `AppContainer.model_lifecycle.status_summary()` feeds `/v1/ops/metrics` (`active_slot_count`, `total_loads`, `total_evictions`, `inference_runs`).

