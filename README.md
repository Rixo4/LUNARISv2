# LUNARIS | Stage 01 starter
Team CYBERPUNK · SW-1 · V3 technical design baseline in `docs/TECHNICAL_LOCK.md`.

## Windows / PowerShell quick start
Install Python 3.11 and Git if needed. Open this extracted directory in VS Code or your terminal.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-data.txt
.\.venv\Scripts\python.exe ml/datasets/stage01.py download
.\.venv\Scripts\python.exe ml/datasets/stage01.py audit
```

If Zenodo returns a rate limit, download the 601.4 MB archive manually from https://zenodo.org/records/14250874 and place it in `scientific_data/downloads/` with the original filename. Then rerun `download` (it verifies MD5 and extracts locally). No 16.4 GB raw download is required just to run the first audit.

## Review results
`scientific_data/manifests/audit_report.json` is the first deliverable; share it and `source_review.csv` for the next step. `tile_audit.csv` contains per-tile labels, dimensions, source ID guesses and hashes. It detects exact byte duplicates, not overlapping geographic crops or visually identical recompressions. All body identities, region groupings, actual GSD, coverage and licensing require review. A missing label is an error; an empty label is not proof of a valid negative. Never deserialize the supplied pickle files.

Use the archive README and upstream LROC metadata to identify lunar sources. Review raw mapped-area shapefiles and independent labels, especially cold spots. The source ID parser follows the publisher's example; confirm it against actual filenames. For unparsed or damaged images, revise the audit logic or remove/quarantine the affected inputs with a recorded reason and rerun. Use `source_review.csv` with one reviewed row per source ID. `body` is moon/mars/earth/exclude, `region_group` groups all observations of overlapping ground, `split` is train/val/test. Set `coverage_review=complete` and `license_review=approved` only with evidence. `provenance=manual_reviewed` for independently reviewed evaluation labels; `mixed_reviewed` only for reviewed training labels. `metadata_ref` links the evidence, `gsd_m_per_px` is verified native scale, `review_notes` records decisions. If sources have mixed quality/scale within them, quarantine them or extend the review to tile level before exporting. Assign approximately 70/15/15 by geographic groups, not random tiles. Exact duplicates must be resolved, even within a split. Record all exclusions. Keep test labels independent from model predictions.

After review:

```powershell
.\.venv\Scripts\python.exe ml/datasets/stage01.py prepare
```

This exports a candidate YOLO segmentation dataset with manifest and split report. It does not prove geographic disjointness or sign off G0. Independently verify footprints and reviewed labels before training.

## Demo imagery
Visit https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO17_2M and obtain the 0.60 m/px orthophoto mosaic, 2 m DTM, confidence product and their metadata/README. The full products can be large. Crop an overlapping 500 m square only after checking native CRS, scale, coverage, nodata and registration. Apollo 17 is not automatically an unseen test area. See `scientific_data/metadata/sources.json`.

## Project scaffold
`backend/main.py` is a health-only FastAPI stub, not a scientific service. Install its separate dependencies and run `python -m uvicorn backend.main:app --reload` from root if desired. `frontend/README.md` contains Next.js initialization instructions. Docker, cloud accounts, model training and GitHub publication are not configured yet. Exact dependencies will be pinned after compatibility tests. Initialize a local repository using `git init -b main` and commit only non-secret code and approved metadata. Large imagery and weights are ignored. Create the remote in your GitHub account before pushing.

## Completion status
- Source catalog and checksum: verified against listings.
- Download/extraction/audit scripts: implemented, fixture tests in `tests/`.
- Real download, counts, annotation review, license confirmation, geographic split, demo crop: pending.
- G0: NOT PASSED. No model training results or real lunar analysis are included.

Run fixture tests: `python -m unittest discover -s tests -v`.
