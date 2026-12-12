# LUNARIS V3.1 — Stage 04F PowerShell Deployment & Operations Scripts Guide

All Windows operational scripts reside under [`scripts/`](file:///C:/FILES/LUNARIS/scripts) and run strictly inside `C:\FILES\LUNARIS` using `.venv-ml` and `.venv-geo`.

| Script | Purpose | Usage |
|---|---|---|
| `scripts/setup_backend.ps1` | Verifies `.venv-ml` (`fastapi`, `pydantic`, `sqlalchemy`, `shapely`, `psycopg`, `boto3`, `jwt`) & `.venv-geo` (`rasterio`, `pyproj`), creates `backend/runtime_data/`. | `powershell -ExecutionPolicy Bypass -File scripts\setup_backend.ps1` |
| `scripts/prepare_offline_demo.ps1` | Runs `scripts/prepare_offline_demo.py` to SHA-256 verify Apollo 17 rasters + cached catalogue + EXP-C weights, execute demo research analysis, prewarm NPZ evidence caches, and emit `offline_demo_manifest.json`. | `powershell -ExecutionPolicy Bypass -File scripts\prepare_offline_demo.ps1` |
| `scripts/start_backend.ps1` | Launches Uvicorn `backend.main:app` in foreground (default) or detached background (`-Background`, recording PID in `backend/runtime_data/lunaris_api.pid`). | `powershell -ExecutionPolicy Bypass -File scripts\start_backend.ps1 -Background` |
| `scripts/start_offline_demo.ps1` | Runs `prepare_offline_demo.ps1` then starts Uvicorn pointing at `backend/runtime_data/offline_demo`. | `powershell -ExecutionPolicy Bypass -File scripts\start_offline_demo.ps1 -Background` |
| `scripts/check_services.ps1` | Waits up to `-WaitSeconds` (default `20`) and verifies `/health`, `/ready`, `/v1/models`, `/v1/datasets`, `/v1/ops/metrics`. | `powershell -ExecutionPolicy Bypass -File scripts\check_services.ps1` |
| `scripts/stop_services.ps1` | Stops **only** the PID recorded in `backend/runtime_data/lunaris_api.pid` cleanly (never touches unrelated services). | `powershell -ExecutionPolicy Bypass -File scripts\stop_services.ps1` |
| `scripts/run_backend_tests.ps1` | Executes Stage 04A–04E backend suite (or full repo suite with `-FullRepoSuite`). | `powershell -ExecutionPolicy Bypass -File scripts\run_backend_tests.ps1` |
| `scripts/export_stage04_contracts.py` | Regenerates `docs/stage04/openapi.json` and `docs/stage04/types.ts`. | `& '.venv-ml\Scripts\python.exe' scripts\export_stage04_contracts.py` |

