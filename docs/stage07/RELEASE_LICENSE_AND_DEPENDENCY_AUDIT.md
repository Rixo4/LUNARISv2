# Stage 07B — Release License, Dependency & Secrets Audit

**Audit Date:** 2026-12-10 (`Task 26`)  
**Policy Reference:** `docs/TECHNICAL_LOCK.md` §8 (*License decision*)

---

## 1. Software Dependencies & License Inventory

| Stack / Layer | Source Lock / Manifest | Key Packages & Licenses | Compliance Status |
| --- | --- | --- | --- |
| **Perception / ML** | `ml/environment/requirements.txt`, `ml/requirements-*.txt`, `.venv-ml` | `ultralytics==8.4.226` (**AGPL-3.0**), `torch`, `sahi` (MIT), `opencv-python` (Apache-2.0) | **AGPL-3.0 Open-Source Release Path** active (`docs/TECHNICAL_LOCK.md` §8); do not close-source without obtaining Ultralytics commercial license or replacing model family. *Note:* `ml/requirements-lock.txt` referenced by `ml/requirements-{ml,colab}.txt` is not yet generated (`Test-Path == False`). |
| **Backend & Science** | `backend/requirements.txt`, `requirements-data.txt`, `requirements-geo.txt` | `fastapi==0.166.0` (MIT), `uvicorn==0.56.0` (BSD-3), `pydantic==2.14.4` (MIT), `sqlalchemy==2.1.10` (MIT), `rasterio>=1.5` (BSD-3), `pyproj>=3.8` (MIT), `Shapely>=2` (BSD-3), `psycopg[binary]==3.3.10` (LGPL-3.0), `boto3==1.44.21` (Apache-2.0), `redis==5.3.1` (MIT), `rq==2.12.0` (BSD-2) | Compatible with open-source AGPL-3.0 distribution |
| **Frontend UI** | `frontend/package.json`, `frontend/package-lock.json` | `cesium` (`^1.126.0`, **Apache-2.0**), `playwright` (**Apache-2.0**), `next` (`^15.2.4`), `react` (`^19.0.0`), `recharts`, `motion`, `zustand`, `@tanstack/react-query`, `tailwindcss`, `vitest` (**MIT**), `lucide-react` (**ISC**), `@fontsource/*` (SIL OFL-1.1 / MIT) | Clean offline Cesium & font bundling (`zeroExternalRequestsOffline = true`). Preserve Cesium Apache-2.0 attribution. |
| **Repository Root License File** | Root directory check | **`LICENSE` / `NOTICE` / `THIRD_PARTY_LICENSES.md` absent in repo root** | **Action Needed Before Public Release (Stage 07D):** Add root `LICENSE` (AGPL-3.0 compatible) and `THIRD_PARTY_LICENSES.md` with Cesium/NASA/Zenodo attributions. |

---

## 2. Scientific Dataset & Weight Attribution

- **BOULDERING 2024 Processed (`Zenodo 14250874`, MD5 `9bca6f6ab69a5090b7b5081189191703`):** `CC-BY-4.0` (`license_verified: true`, `scientific_data/metadata/sources.json`).
- **BOULDERING 2024 Raw (`Zenodo 14250970`, MD5 `d61c070d875fcb1aecb638e45ea49a3d`):** `CC-BY-4.0`.
- **BoulderNet (`Zenodo 8171052`):** `CC-BY-4.0`.
- **NASA LROC `NAC_DTM_APOLLO17_2M`:** NASA/GSFC/Arizona State University LROC PDS RDR public domain imagery & elevation attribution.
- **Weight Redistribution Hold:** `EXP-C` `best.pt` (`23,317,085` B) is derived from `EXP-B` + `EXP-C` using `CC-BY-4.0` data and `ultralytics` (**AGPL-3.0**). Must remain excluded from Git (`.gitignore` enforced) and distributed only under verified attribution/AGPL terms.

---

## 3. Secrets & Large Runtime Artifacts Audit

- **Tracked `.env` Files:** `.env.example` only (`.env` not present). Regex scan across `backend/`, `frontend/`, `deploy/`, `scripts/`, `.env.example` found **0 hardcoded API keys, JWTs, passwords, or private keys**.
- **Runtime Databases & Weights:** `.gitignore` properly excludes `backend/runtime_data/`, `*.sqlite3`, `*.pt` checkpoints, `.venv*`, `node_modules/`, and `.next/`. Zero credentials or runtime DBs tracked in Git.
