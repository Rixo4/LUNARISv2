# LUNARIS V3.0 — Final Evaluation Approval & G0 Verification Audit

**Final Status:** `G0_BLOCKED_EXPORT_FAILURE`  
**Mode:** Verification only (no automatic remediation, no training, no weight downloads)

---

## 1. Evaluation Review Audit (`review_decisions.csv`)
- **Evaluation tiles verified:** `98` (`44` val + `54` test)
- **Approved tiles (recalculated from `review_decisions.csv`):** `98/98` (`192/192` across all queues; `0` pending, `0` unresolved, `0` rejected, `0` correction_requested)
- **CSV integrity:** `192` rows, `192` unique images (`0` duplicates)
- **Reviewer breakdown:** `rix` (`129`), `oxo` (`63`)
- **Reviewer identity limitation:** Reviewer IDs are freely entered strings in the local review app, not cryptographically authenticated identities.
- **Stale manifests on disk:** `review_progress.json` (`133` approved / `59` `correction_requested`) and `experiment_dataset_manifest.json` (`approved_for_evaluation: false`) have not been regenerated since the latest approvals.

---

## 2. Independent Correction Approval Audit
- **Corrected tiles with `polygon_correction` record:** `1` (`boulder2024/train/images/M104827900_0637_image.png`, `v1`)
  - **Correction author:** `rix` | **Independent reviewer:** `oxo` (`author != reviewer`: `True`)
  - **Polygon geometry valid:** `True` (`221` polygons, `changed_polygons: {added: 0, removed: 0}`)
  - **Overlay-to-hash check:** **FAILED** — `corrected_labels/M104827900_0637_image_v1.txt` on disk has CRLF (`\r\n`) bytes from `2026-12-06T10:46:31Z`, so its SHA-256 does not match `polygons_sha256` (`91c345d5...`).
- **Remaining 58 previously flagged tiles:** Re-approved in `review_decisions.csv` without a `polygon_correction` record.

---

## 3. Source-Data & Geographic Integrity
- **Original Bouldering2024 checksums:** `4,976/4,976` verified against `tile_audit.csv`, `0` mismatches, `original_sources_modified: false`.
- **Geographic leakage:** `leakage_free: true`, `0` cross-split leaks, `0` cross-split duplicates.

---

## 4. Stage 01C Export Verification (Isolated Temp Dry-Run)
- **`scientific_data/prepared/` exists:** `False` (`0` exported labels).
- **Isolated temp export test:** **FAILED** with `ValueError: Correction overlay SHA-256 mismatch: .../corrected_labels/M104827900_0637_image_v1.txt`.

---

## 5. Automated Tests & All 12 G0 Checks
- **Automated tests (`.\.venv-train\Scripts\python.exe -m unittest discover -s tests -v`):** **44/44 passed, 0 failed, 0 skipped** (`18.447s`).
- **Readiness gate (`ml.training.readiness`):** **`BLOCKED`** (`ready_for_stage_02b: false`).

| G0 Check | Status |
|---|---|
| `1_all_planetary_sources_classified` | PASS |
| `2_lunar_source_metadata_verified` | PASS |
| `3_dataset_licensing_documented_and_approved` | PASS |
| `4_invalid_and_quarantined_annotations_accounted_for` | PASS |
| `5_geographic_groups_validated` | PASS |
| `6_training_val_test_spatially_independent` | PASS |
| `7_evaluation_labels_human_approved` | FAIL (`experiment_dataset_manifest.json` stale: `approved_for_evaluation=false`) |
| `8_coverage_completeness_reviewed` | PASS |
| `9_mixed_provenance_identified` | PASS |
| `10_approved_yolo_datasets_exported` | FAIL (`scientific_data/prepared/` missing; overlay SHA-256 mismatch blocks export) |
| `11_dataset_files_match_manifests` | PASS (`4,976/4,976` extracted files verified) |
| `12_apollo17_imagery_and_dem_validated` | PASS |

---

## 6. Outstanding Blockers
1. Re-save (or re-submit) `M104827900_0637_image_v1.txt` with LF bytes via the updated correction workflow so its file SHA-256 matches `polygons_sha256` (and confirm whether the other 58 tiles intended polygon edits or approval as-is).
2. Run `ml.datasets.stage01c` to refresh `experiment_dataset_manifest.json` / `review_progress.json` and export `scientific_data/prepared/`.
3. Re-run `ml.training.readiness` to verify `READY_FOR_STAGE_02B`.
