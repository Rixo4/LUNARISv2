# LUNARIS V3.1 — Frontend & Full-Stack Local Startup Guide

## Prerequisites
- Python `.venv-ml` & `.venv-geo` prepared (`scripts/setup_full_application.ps1`)
- Node.js (`v24.14.0+`) & `frontend/node_modules` installed

## One-Command Offline Startup (Backend `8000` + Production Frontend `3000`)

```powershell
# 1. Verify assets, prewarm Apollo 17 offline DB, sync Cesium assets, and start production stack
powershell -ExecutionPolicy Bypass -File scripts/start_lunaris.ps1

# Use -ForceRebuild if you pulled new frontend code changes:
powershell -ExecutionPolicy Bypass -File scripts/start_lunaris.ps1 -ForceRebuild

# 2. Check live health & DB status:
powershell -ExecutionPolicy Bypass -File scripts/check_lunaris.ps1

# 3. Stop only LUNARIS-owned PIDs cleanly:
powershell -ExecutionPolicy Bypass -File scripts/stop_lunaris.ps1
```

## Active Development Mode (Fast Refresh)
For incremental frontend development without rebuilding `.next` on every change:
```powershell
# Terminal 1 (Offline Backend with 1200 req/min local-demo budget):
powershell -ExecutionPolicy Bypass -File scripts/start_offline_demo.ps1

# Terminal 2 (Next.js Fast Refresh Dev Server):
cd C:\FILES\LUNARIS\frontend
$env:NEXT_PUBLIC_LUNARIS_API_URL = "http://127.0.0.1:8000"
npm.cmd run dev
```

## URLs
- **Application Entry:** `http://127.0.0.1:3000`
- **Apollo 17 Direct Guided Tour:** `http://127.0.0.1:3000/workspace?demo=apollo17`
- **Backend OpenAPI Swagger Docs:** `http://127.0.0.1:8000/docs`
