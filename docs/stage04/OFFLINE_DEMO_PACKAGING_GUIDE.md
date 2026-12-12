# LUNARIS V3.1 — Stage 04F Offline Demonstration Packaging Guide

Generator: [`scripts/prepare_offline_demo.py`](file:///C:/FILES/LUNARIS/scripts/prepare_offline_demo.py) / [`scripts/prepare_offline_demo.ps1`](file:///C:/FILES/LUNARIS/scripts/prepare_offline_demo.ps1)  
Output Workspace (git-ignored): `backend/runtime_data/offline_demo/`  
Manifest: `backend/runtime_data/offline_demo/offline_demo_manifest.json`

## Verified Checksummed Assets Included (Zero Credentials)
| Asset | Path | Size (bytes) | SHA-256 Prefix |
|---|---|---:|---|
| Apollo 17 Orthomosaic | `scientific_data/sample_regions/apollo17/imagery/orthomosaic.tif` | `532,202` | `0cb4a4ce8ad3...` |
| Apollo 17 DEM (`2.0 m/px`) | `scientific_data/sample_regions/apollo17/terrain/dem.tif` | `155,893` | `0bc33b8976b8...` |
| Apollo 17 Coverage Mask | `scientific_data/sample_regions/apollo17/masks/coverage.tif` | `12,696` | `7759cb90e490...` |
| Stage 03E Cached Catalogue | `science/reports/apollo17_photometry_v1/boulder_catalogue_stage03e.json` | `1,640,229` | `7cc18bd20cec...` |
| Fallback EXP-C Weights | `runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt` | `23,317,085` | `373073d0b41b...` |

## Reproducible Startup Sequence
```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_offline_demo.ps1 -Background
powershell -ExecutionPolicy Bypass -File scripts\check_services.ps1 -WaitSeconds 30
# When finished:
powershell -ExecutionPolicy Bypass -File scripts\stop_services.ps1
```
Verified cleanly via PowerShell automation (`task-2764`): preseeded demo analysis `an_5895d5d04672` (`COMPLETED_WITH_LIMITATIONS`), `ready=True`, `models=3`, `datasets=1`, `g1=False`, `g2=False`, zero internet dependency.

