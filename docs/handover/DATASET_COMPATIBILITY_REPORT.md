# LUNARIS V3.1 — Dataset Compatibility & Scientific Governance Report

## 1. Summary of Two Independent Review Tracks

| Dimension | Local Track (`C:\FILES\LUNARIS`) | GitHub Sync Track (`C:\FILES\LUNARIS_SYNC`, `88a6ebb`) |
| --- | --- | --- |
| Reviewer IDs in CSV | `idxy` (182), `1`–`9` (10 legacy/test rows) | `rix` (129), `oxo` (63) |
| Review Auth Mode | Unauthenticated local UI | Historical CSV (`rix`/`oxo`) unauthenticated (`reviewer_identity_audit.json`), then `auth.py` (PBKDF2) added (`reviewers.json` empty) + JSONL audit log for Dec 6 corrections |
| Total Queued Decisions | 192 / 192 reviewed | 192 / 192 reviewed |
| Approved / Rejected | **153 approved / 39 rejected** | **192 approved / 0 rejected** |
| Evaluation Breakdown (`val` / `test`) | `74` approved, `24` rejected (`val`: 35, `test`: 39) | `98` approved, `0` rejected (`val`: 44, `test`: 54) |
| Coldspot Sample QA (`empty_10` + `stratified_84`) | `3/10` empty + `76/84` stratified approved (`15` rejected) | `10/10` empty + `84/84` stratified approved (`0` rejected) |
| Polygon Corrections on Val/Test | `0` polygon edits (`annotation_corrections.json`: 1 entry) | `M104827900_0637_image.png` corrected `v1`->`v2` (CRLF->LF normalized; SHA-256 `91c345d5...`), signed off by `oxo` |
| `EXP-A` Train Tiles | 553 (`7` manual groups) | 553 (`7` manual groups) |
| `EXP-B` Train Tiles | **4,564** | **4,579** |
| Shared Evaluation Fingerprint | Local `35/39` export | `9285211dbf30e3620b5e2aa7594d8bbf77f8e48c8859381720d17e01d063b407` (`44` val, `54` test) |
| Geographic Leakage | `leakage_free: true`, `0` cross-split leaks | `leakage_free: true`, `0` cross-split leaks |

---

## 2. Provenance & Governance Observations

1. **Metrics Between Tracks Are NOT Directly Comparable:**
   - Teammate's `EXP-A`, `EXP-B`, and `EXP-C` scores (`val=44` with `2,803` instances; `test=54` with `3,536` instances) were computed on `98/98` approved tiles.
   - Local Colab-exported `shared_evaluation_v1` excludes `24` tiles rejected by `idxy` (`9` val, `15` test), leaving `val=35` and `test=39`.
   - Any model trained locally or evaluated on the `idxy` `35/39` split **cannot** be compared numerically against `88a6ebb`'s `EXP-C` metrics unless re-evaluated against the exact same evaluation split and manifest.

2. **Teammate Track Remediation History (`docs/stage02a/`):**
   - Historical review decisions (`192` rows, `rix` / `oxo`) were originally entered without cryptographic session tokens (`reviewer_identity_audit.json`).
   - On `2026-12-06`, `no_change_adjudication_report.json` flagged `58` tiles re-approved without separate `no_change_adjudication` records and `1` CRLF/LF hash mismatch on `M104827900_0637_image_v1.txt`.
   - Subsequent updates normalized `M104827900_0637_image_v2.txt` (logged in `review_audit_log.jsonl`), approved `v2` (`reviewer_id: oxo`, `correction_author: rix`), updated `evaluation_fingerprint.json` (`2026-12-08T13:28:14Z`), and marked `training_readiness_report.json` as `READY_FOR_STAGE_02B`.

3. **Reconstructed Teammate Dataset Verification inside `C:\FILES\LUNARIS`:**
   - Normalized `M104827900_0637_image_v2.txt` to LF (`91c345d5...`, `.gitattributes` enforced) and re-exported teammate's exact `192/192` datasets into `scientific_data/prepared/` (with local `idxy` preserved untouched in `scientific_data/prepared_local_idxy/` and `scientific_data/manifests/tracks/local_idxy/`).
   - Verified byte-for-byte hash match: `lunar_manual_v1` `e20a5cc7...`, `lunar_mixed_v1` `80ad793b...`, `shared_evaluation_v1` `9285211d...`.

---

## 3. Synchronization Decision Policy

- **Authoritative Manifest Set on `integration/stage02-sync` (`C:\FILES\LUNARIS`):** Keep teammate's `scientific_data/manifests/` (`88a6ebb`) intact alongside reconstructed `scientific_data/prepared/` so `runs/stage02b/` checkpoints and `final_model_record.json` provenance remain 100% consistent.
- **Preserved Local `idxy` Decisions & Exports in `C:\FILES\LUNARIS`:** Stored separately in `scientific_data/manifests/tracks/local_idxy/` and `scientific_data/prepared_local_idxy/`, plus committed on Git branch `backup/local-idxy-stage02`. See [ANNOTATION_DISAGREEMENT_REPORT.md](ANNOTATION_DISAGREEMENT_REPORT.md) for the `40` conflict tiles and post-`EXP-C` evaluation protocol.
