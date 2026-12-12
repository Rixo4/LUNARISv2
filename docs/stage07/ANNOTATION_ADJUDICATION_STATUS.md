# Stage 07B — Annotation Disagreement & Adjudication Audit

**Audit Date:** 2026-12-10 (`Task 11`)  
**Scope:** Reconciliation status between original GitHub review track (`192/192` approved by `rix`/`oxo`) and local review track (`153` approved / `39` rejected by `idxy`).

---

## 1. Exact Recorded Queue & Review Track State

| Artifact | Path | Observed State & Counts |
| --- | --- | --- |
| Disagreement Queue | `scientific_data/manifests/review/disagreement_queue.csv` & `disagreement_summary.json` | **`40` total conflict rows**: **`25` HIGH-priority evaluation conflicts** (`9` `val` `decision_disagreement`, `1` `val` `label_version_difference` on `EVAL-0001`/`M104827900_0637_image.png` v1 vs v2, `15` `test` `decision_disagreement`) + **`15` MEDIUM-priority training conflicts** (`7` `coldspot_empty_10`, `8` `coldspot_stratified`). Unanimous identical core = `34` `val` + `39` `test`. |
| Teammate Review Track | `scientific_data/manifests/review/review_decisions.csv`, `review_progress.json`, `review_audit_log.jsonl` | `192` rows (`129` `rix`, `63` `oxo`, `192` `approved`, `0` `rejected`). `68` log entries (last entry `2026-12-06T12:16:31Z`). |
| Local `idxy` Track | `scientific_data/manifests/tracks/local_idxy/review/{review_decisions.csv, review_progress.json}` | `192` rows (`153` `approved`, `39` `rejected`: `24` eval + `15` coldspot train). Preserved intact. |
| Governance Audits | `docs/stage02a/no_change_adjudication_report.json` & `reviewer_identity_audit.json` | **`58`** previously `correction_requested` tiles were re-approved without `no_change_adjudication` records (`status: BLOCKED_MISSING_NO_CHANGE_ADJUDICATIONS`); `authenticated_session_approvals_count: 0` (`status: UNVERIFIED_HISTORICAL_IDENTITIES`). |
| **Third-Reviewer Output** | `scientific_data/manifests/tracks/reconciled_v2/` | **Does not exist (`Test-Path == False`)**. **`0 / 25` evaluation disputes and `0 / 15` training disputes resolved.** |
| Adjudication Tooling | `ml/review_app/app.py` | Ready (`?queue=disagreement_eval`, `/api/adjudicate`, `/api/adjudicate/correction`), but unexecuted by human adjudicators (`tools/review_app.py` path does not exist). |

---

## 2. Scientific Eligibility Consequences

- Both original tracks remain strictly separated and unblended (`shared_evaluation_v1` reflects historical `192/192` provenance for reproducing `EXP-C` only).
- Because `25` of `98` evaluation tiles remain disputed (`0/25` resolved), **claims of fully adjudicated independent evaluation remain blocked** until human third-reviewer adjudication completes in `ml/review_app/app.py` and writes a versioned `reconciled_v2` manifest.
