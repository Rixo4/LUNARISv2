# Offline Windows & Local Workstation Backend Guide

LUNARIS Stage 04A + 04B (`LUNARIS CORE`) runs completely offline on Windows 11 inside `C:\FILES\LUNARIS\.venv-ml\Scripts\python.exe` with zero Redis/Docker dependencies in default `local` mode.

---

## 1. Exact Verified Startup & Verification Commands

### Start API Server (with embedded local persistent worker pool)
```powershell
cd C:\FILES\LUNARIS
.\scripts\start_api.ps1
```
Equivalent raw command:
```powershell
& 'C:\FILES\LUNARIS\.venv-ml\Scripts\python.exe' -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Verify Live Server Endpoints
```powershell
.\scripts\smoke_test_api.ps1
```

### Run Live Apollo 17 E2E + Latency + Restart Benchmark
```powershell
& 'C:\FILES\LUNARIS\.venv-ml\Scripts\python.exe' scripts\run_stage04_apollo17_e2e.py
```

### Run Automated Stage 04 & Full Regression Tests
```powershell
& 'C:\FILES\LUNARIS\.venv-ml\Scripts\python.exe' -m pytest tests\test_stage04_backend.py -v
& 'C:\FILES\LUNARIS\.venv-ml\Scripts\python.exe' -m pytest tests\ -v
```

### Optional Redis + RQ Worker Mode (Linux / Docker Redis)
This host does not currently have `redis-server` or `docker` installed (`GET /ready` reports `optional_redis_queue.available = false`). When deployed with Redis:
```powershell
$env:LUNARIS_QUEUE_BACKEND = "redis"
$env:LUNARIS_REDIS_URL = "redis://127.0.0.1:6379/0"
.\scripts\start_worker.ps1
```
Note: On Windows, RQ's default fork worker requires POSIX `fork()`; native Windows Redis deployments require `SimpleWorker` or WSL2/Linux containers.

---

## 2. Environment Files & Git Hygiene
- Template config: `.env.example` (no secrets).
- Local runtime artifacts & SQLite WAL DB default to `backend/runtime_data/`, ignored by `.gitignore`.
- Temporary test runs use isolated pytest `tmp_path` directories (`test_stage04_backend.py`) or temporary directories (`run_stage04_apollo17_e2e.py`).
