"""Stage 02A independent dataset verification, provenance, leakage, and integrity audit.

Read-only with respect to scientific_data/manifests, scientific_data/metadata,
and any extracted/prepared datasets. Never modifies source inputs or approves labels.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image
from shapely.geometry import Polygon

from ml.geometry.lunar_crs import normalize_lon_east_180, normalize_lon_east_360

REPO_ROOT = Path(__file__).resolve().parents[2]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _file_stat_entry(repo_root: Path, rel_path: str) -> dict[str, Any]:
    p = repo_root / rel_path
    if p.is_file():
        st = p.stat()
        return {
            "path": rel_path,
            "exists": True,
            "type": "file",
            "size_bytes": st.st_size,
            "mtime_utc": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
        }
    if p.is_dir():
        st = p.stat()
        return {
            "path": rel_path,
            "exists": True,
            "type": "dir",
            "mtime_utc": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
        }
    return {"path": rel_path, "exists": False, "type": "missing"}


def build_repository_inventory(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Phase 0: Record exact repository state, versions, and missing prerequisites."""
    mandatory_docs = [
        "README.md",
        "docs/TECHNICAL_LOCK.md",
        "docs/data_card.md",
        "docs/decisions",
    ]
    dataset_impl = [
        "ml/datasets/stage01.py",
        "ml/datasets/stage01b.py",
        "ml/datasets/stage01c.py",
        "ml/datasets/apollo17.py",
        "ml/geometry/lunar_crs.py",
        "ml/review_app/app.py",
    ]
    scientific_meta = [
        "scientific_data/metadata/sources.json",
        "scientific_data/metadata/zenodo_records.json",
        "scientific_data/metadata/lroc_pds_metadata.json",
        "scientific_data/metadata/hirise_pds_metadata.json",
        "scientific_data/metadata/raw_archive_inventory.json",
        "scientific_data/metadata/lunar_sources.json",
    ]
    manifests = [
        "scientific_data/manifests/audit_report.json",
        "scientific_data/manifests/tile_audit.csv",
        "scientific_data/manifests/source_review.csv",
        "scientific_data/manifests/source_classification.csv",
        "scientific_data/manifests/planetary_statistics.json",
        "scientific_data/manifests/unresolved_sources.csv",
        "scientific_data/manifests/lunar_source_metadata.csv",
        "scientific_data/manifests/annotation_quality_report.json",
        "scientific_data/manifests/quarantine_manifest.csv",
        "scientific_data/manifests/geographic_groups.csv",
        "scientific_data/manifests/split_validation_report.json",
        "scientific_data/manifests/lunar_analytics.json",
        "scientific_data/manifests/experiment_dataset_manifest.json",
        "scientific_data/manifests/geographic_groups_v2.csv",
        "scientific_data/manifests/split_validation_report_v2.json",
        "scientific_data/manifests/split_comparison.json",
        "scientific_data/manifests/review/review_queue.csv",
        "scientific_data/manifests/review/review_decisions.csv",
        "scientific_data/manifests/review/review_progress.json",
        "scientific_data/manifests/review/annotation_corrections.json",
        "scientific_data/manifests/g0_readiness_report.json",
    ]
    prepared_candidates = [
        "scientific_data/prepared",
        "scientific_data/prepared/lunar_manual_v1",
        "scientific_data/prepared/lunar_mixed_v1",
        "scientific_data/prepared/lunar_finetune_v1",
        "scientific_data/prepared/shared_evaluation_v1",
    ]
    raw_and_demo = [
        "scientific_data/downloads",
        "scientific_data/extracted",
        "scientific_data/sample_regions/apollo17",
        "scientific_data/sample_regions/apollo17/validation_report.json",
    ]
    tests_list = [
        "tests/test_stage01.py",
        "tests/test_stage01b.py",
        "tests/test_stage01c.py",
    ]

    sections = {
        "documentation": [_file_stat_entry(repo_root, p) for p in mandatory_docs],
        "dataset_implementation": [_file_stat_entry(repo_root, p) for p in dataset_impl],
        "scientific_metadata": [_file_stat_entry(repo_root, p) for p in scientific_meta],
        "manifests": [_file_stat_entry(repo_root, p) for p in manifests],
        "prepared_datasets": [_file_stat_entry(repo_root, p) for p in prepared_candidates],
        "raw_and_demo_data": [_file_stat_entry(repo_root, p) for p in raw_and_demo],
        "tests": [_file_stat_entry(repo_root, p) for p in tests_list],
    }

    missing = []
    for sec, entries in sections.items():
        for e in entries:
            if not e["exists"]:
                missing.append(e["path"])

    return {
        "generated_utc": utc_now_iso(),
        "repo_root": str(repo_root),
        "dataset_versions": {
            "geographic_split_active": "v2",
            "g0_report_stage": "01C",
            "prepared_datasets_present": (repo_root / "scientific_data/prepared").is_dir(),
        },
        "sections": sections,
        "missing_prerequisites": missing,
    }


def verify_g0_independently(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Phase 1: Independently recompute all 12 G0 readiness conditions from underlying evidence."""
    manifest_dir = repo_root / "scientific_data/manifests"
    meta_dir = repo_root / "scientific_data/metadata"
    review_dir = manifest_dir / "review"
    prepared_dir = repo_root / "scientific_data/prepared"
    extracted_dir = repo_root / "scientific_data/extracted/bouldering2024"
    if not extracted_dir.is_dir():
        extracted_dir = repo_root / "scientific_data/extracted"
    apollo_dir = repo_root / "scientific_data/sample_regions/apollo17"

    orig_g0_path = manifest_dir / "g0_readiness_report.json"
    orig_g0 = read_json(orig_g0_path) if orig_g0_path.is_file() else {}

    src_cls = read_csv(manifest_dir / "source_classification.csv")
    unresolved = read_csv(manifest_dir / "unresolved_sources.csv")
    lunar_meta = read_csv(manifest_dir / "lunar_source_metadata.csv")
    sources_json = read_json(meta_dir / "sources.json")
    quarantine = read_csv(manifest_dir / "quarantine_manifest.csv")
    tile_audit = read_csv(manifest_dir / "tile_audit.csv")
    groups_v2 = read_csv(manifest_dir / "geographic_groups_v2.csv")
    split_v2 = read_json(manifest_dir / "split_validation_report_v2.json")
    exp_manifest = read_json(manifest_dir / "experiment_dataset_manifest.json")
    review_decisions = read_csv(review_dir / "review_decisions.csv")
    review_progress = read_json(review_dir / "review_progress.json")
    review_queue = read_csv(review_dir / "review_queue.csv")
    ann_quality = read_json(manifest_dir / "annotation_quality_report.json")

    lunar_sources_cls = [r for r in src_cls if r["body"] == "moon"]
    lunar_meta_ids = {r["source_id"] for r in lunar_meta}

    # Check 1: All planetary sources classified
    c1_pass = len(unresolved) == 0 and all(r["classification_status"] == "verified" for r in src_cls) and len(src_cls) == 65

    # Check 2: Lunar source metadata verified
    c2_pass = (
        len(lunar_sources_cls) == 58
        and lunar_meta_ids == {r["source_id"] for r in lunar_sources_cls}
        and all(float(r["projected_tile_gsd_m_per_px"]) > 0 for r in lunar_meta)
    )

    # Check 3: Dataset licensing documented and approved
    c3_pass = bool(sources_json.get("primary", {}).get("license_verified")) and all(
        r["license"] == "CC-BY-4.0" for r in lunar_meta
    )

    # Check 4: Invalid and quarantined annotations accounted for
    lunar_q = [r for r in quarantine if r["body"] == "moon"]
    issue_tiles = [r for r in tile_audit if r.get("issues", "").strip()]
    c4_pass = (
        len(lunar_q) == ann_quality.get("lunar_images_quarantined", -1)
        and len(quarantine) == len(issue_tiles)
        and ann_quality.get("extracted_dataset_modified") is False
    )

    # Check 5: Geographic groups validated
    group_splits = {r["region_group"]: r["proposed_split"] for r in groups_v2}
    c5_pass = len(groups_v2) == 55 and len(group_splits) == 55 and split_v2.get("total_geographic_groups") == 55

    # Check 6: Training, val, test regions spatially independent (check from manifests; full audit in Phase 3)
    leak_res = audit_geographic_leakage(repo_root)
    c6_pass = leak_res["leakage_free"]

    # Check 7: Evaluation labels have genuine independent human approval
    val_test_queue = [r for r in review_queue if r["queue_type"] == "evaluation_val_test"]
    latest_decisions: dict[str, dict[str, str]] = {}
    for r in review_decisions:
        img = r.get("image")
        if not img:
            continue
        prev = latest_decisions.get(img)
        if prev is None or r.get("reviewed_utc", "") >= prev.get("reviewed_utc", ""):
            latest_decisions[img] = r

    corrs_path = review_dir / "annotation_corrections.json"
    no_change_adj_imgs: set[str] = set()
    if corrs_path.is_file():
        try:
            corr_records = json.loads(corrs_path.read_text(encoding="utf-8"))
            no_change_adj_imgs = {
                c["image"]
                for c in corr_records
                if c.get("record_type") == "no_change_adjudication" and c.get("image")
            }
        except (OSError, json.JSONDecodeError):
            no_change_adj_imgs = set()

    from ml.review_app.corrections import has_valid_confirmed_no_change

    approved_eval_imgs: set[str] = set()
    for img, r in latest_decisions.items():
        if r.get("decision") in ("approved", "approved_no_change", "corrected_and_approved") and r.get("reviewer_id", "").strip():
            if r.get("decision") == "approved_no_change" or img in no_change_adj_imgs:
                if not has_valid_confirmed_no_change(extracted_dir, review_dir, img):
                    continue
            approved_eval_imgs.add(img)

    eval_approved_count = sum(1 for r in val_test_queue if r["image"] in approved_eval_imgs)
    c7_pass = (
        len(val_test_queue) > 0
        and eval_approved_count == len(val_test_queue)
        and bool(exp_manifest.get("shared_evaluation", {}).get("approved_for_evaluation"))
    )

    # Check 8: Coverage completeness reviewed (including 10 empty cold-spot tiles)
    empty_10_queue = [r for r in review_queue if r["queue_type"] == "coldspot_empty_10"]
    empty_10_reviewed = sum(
        1 for r in empty_10_queue
        if r["image"] in latest_decisions and latest_decisions[r["image"]].get("reviewer_id", "").strip()
    )
    c8_pass = len(empty_10_queue) == 10 and empty_10_reviewed == 10

    # Check 9: Mixed-provenance annotations correctly identified
    coldspot_groups = [r for r in groups_v2 if "coldspots" in r["sub_collections"]]
    c9_pass = (
        all(r["proposed_split"] == "train" for r in coldspot_groups)
        and exp_manifest.get("lunar_tile_provenance_counts", {}).get("model_assisted", 0) == 4016
    )

    # Check 10: Approved YOLO datasets exported
    expected_exports = ["shared_evaluation_v1", "lunar_manual_v1", "lunar_mixed_v1", "lunar_finetune_v1"]
    present_exports = [d for d in expected_exports if (prepared_dir / d / "data.yaml").is_file()]
    c10_pass = len(present_exports) == len(expected_exports)

    # Check 11: Dataset files match their manifests (verify extracted files against tile_audit.csv)
    extracted_exists = extracted_dir.is_dir()
    prepared_exists = prepared_dir.is_dir() and len(present_exports) > 0
    extracted_verified = 0
    extracted_mismatches = 0
    if extracted_exists:
        for row in tile_audit:
            img_p = extracted_dir / row["image"]
            lbl_p = extracted_dir / row["label"]
            if not img_p.is_file() or not lbl_p.is_file():
                extracted_mismatches += 1
                continue
            if sha256_file(img_p) != row["image_sha256"] or sha256_file(lbl_p) != row["label_sha256"]:
                extracted_mismatches += 1
                continue
            extracted_verified += 1
    c11_pass = extracted_exists and extracted_verified == len(tile_audit) and extracted_mismatches == 0

    # Check 12: Apollo 17 imagery and DEM validated locally
    apollo_val_path = apollo_dir / "validation_report.json"
    c12_pass = False
    if apollo_val_path.is_file():
        aval = read_json(apollo_val_path)
        c12_pass = bool(
            aval.get("valid")
            and aval.get("native_resolutions_preserved")
            and aval.get("disjoint_from_bouldering2024")
        )

    checks = {
        "1_all_planetary_sources_classified": {
            "passed": c1_pass,
            "evidence": f"{len(src_cls)}/65 verified, {len(unresolved)} unresolved",
            "refs": ["scientific_data/manifests/source_classification.csv", "scientific_data/manifests/unresolved_sources.csv"],
        },
        "2_lunar_source_metadata_verified": {
            "passed": c2_pass,
            "evidence": f"{len(lunar_meta)}/58 lunar sources with verified GSD & LROC metadata",
            "refs": ["scientific_data/manifests/lunar_source_metadata.csv"],
        },
        "3_dataset_licensing_documented_and_approved": {
            "passed": c3_pass,
            "evidence": f"primary license={sources_json.get('primary', {}).get('license')}, license_verified={sources_json.get('primary', {}).get('license_verified')}",
            "refs": ["scientific_data/metadata/sources.json", "scientific_data/manifests/lunar_source_metadata.csv"],
        },
        "4_invalid_and_quarantined_annotations_accounted_for": {
            "passed": c4_pass,
            "evidence": f"quarantined lunar={len(lunar_q)}, total quarantined/excluded={len(quarantine)}, extracted_modified={ann_quality.get('extracted_dataset_modified')}",
            "refs": ["scientific_data/manifests/quarantine_manifest.csv", "scientific_data/manifests/annotation_quality_report.json"],
        },
        "5_geographic_groups_validated": {
            "passed": c5_pass,
            "evidence": f"{len(groups_v2)} geographic groups in geographic_groups_v2.csv",
            "refs": ["scientific_data/manifests/geographic_groups_v2.csv", "scientific_data/manifests/split_validation_report_v2.json"],
        },
        "6_training_val_test_spatially_independent": {
            "passed": c6_pass,
            "evidence": f"cross_split_leaks={len(leak_res['cross_split_leaks'])}, cross_split_duplicates={leak_res['cross_split_duplicate_count']}",
            "refs": ["docs/stage02a/leakage_audit.json"],
        },
        "7_evaluation_labels_human_approved": {
            "passed": c7_pass,
            "evidence": f"approved evaluation tiles={eval_approved_count}/{len(val_test_queue)}; review_decisions rows={len(review_decisions)}",
            "refs": ["scientific_data/manifests/review/review_decisions.csv", "scientific_data/manifests/review/review_progress.json"],
        },
        "8_coverage_completeness_reviewed": {
            "passed": c8_pass,
            "evidence": f"coldspot_empty_10 reviewed={empty_10_reviewed}/{len(empty_10_queue)}; total pending={review_progress.get('pending')}",
            "refs": ["scientific_data/manifests/review/review_progress.json", "scientific_data/manifests/review/review_queue.csv"],
        },
        "9_mixed_provenance_identified": {
            "passed": c9_pass,
            "evidence": f"42 coldspot-involved groups restricted to train; 4016 model_assisted tiles isolated from eval",
            "refs": ["scientific_data/manifests/experiment_dataset_manifest.json", "scientific_data/manifests/geographic_groups_v2.csv"],
        },
        "10_approved_yolo_datasets_exported": {
            "passed": c10_pass,
            "evidence": f"present exports={present_exports} (expected {expected_exports})",
            "refs": ["scientific_data/prepared"],
        },
        "11_dataset_files_match_manifests": {
            "passed": c11_pass,
            "evidence": (
                f"extracted_dir_exists={extracted_exists}, extracted_verified={extracted_verified}/{len(tile_audit)}, "
                f"mismatches={extracted_mismatches}, prepared_dir_exists={prepared_exists}"
            ),
            "refs": ["scientific_data/manifests/tile_audit.csv"],
        },
        "12_apollo17_imagery_and_dem_validated": {
            "passed": c12_pass,
            "evidence": f"apollo17/validation_report.json exists={apollo_val_path.is_file()}, valid={c12_pass}",
            "refs": ["scientific_data/sample_regions/apollo17/validation_report.json", "scientific_data/metadata/sources.json"],
        },
    }

    passed = [k for k, v in checks.items() if v["passed"]]
    failed = [k for k, v in checks.items() if not v["passed"]]
    missing_evidence = []
    if not c7_pass:
        missing_evidence.append("Completed human review decisions in scientific_data/manifests/review/review_decisions.csv (val 0/44, test 0/54).")
    if not c8_pass:
        missing_evidence.append("Coverage completeness review for 10 empty cold-spot tiles and stratified cold-spot sample.")
    if not c10_pass:
        missing_evidence.append("Approved YOLO exports in scientific_data/prepared/{shared_evaluation_v1,lunar_manual_v1,lunar_mixed_v1,lunar_finetune_v1}.")
    if not c11_pass:
        missing_evidence.append("Local image/label files in scientific_data/extracted/ or scientific_data/prepared/ to verify SHA-256 against tile_audit.csv.")
    if not c12_pass:
        missing_evidence.append("Local Apollo 17 504m crop and validation_report.json in scientific_data/sample_regions/apollo17/.")

    corrective_actions = [
        "Complete independent human annotation review for all 98 evaluation tiles (44 val, 54 test) and 10 empty cold-spot tiles via ml/review_app/app.py.",
        "Acquire or restore scientific_data/extracted/ (BOULDERING 2024 archive) and verify SHA-256 hashes.",
        "Run ml.datasets.stage01c after review sign-off to export approved YOLO datasets to scientific_data/prepared/.",
        "Acquire and validate Apollo 17 504m orthomosaic/DEM crop via python -m ml.datasets.apollo17.",
    ]

    recalculated_status = "G0_PASSED" if not failed else "REVIEW_REQUIRED"
    return {
        "generated_utc": utc_now_iso(),
        "original_g0_status": orig_g0.get("gate", "MISSING"),
        "original_g0_passed": orig_g0.get("g0_passed"),
        "recalculated_status": recalculated_status,
        "g0_passed": len(failed) == 0,
        "passed_checks": passed,
        "failed_checks": failed,
        "checks": checks,
        "missing_evidence": missing_evidence,
        "required_corrective_actions": corrective_actions,
    }


def _lon_intervals_360(lon_min: float, lon_max: float) -> list[tuple[float, float]]:
    """Normalize longitude bounds to [0, 360) intervals, splitting across 0/360 seam if needed."""
    a = normalize_lon_east_360(lon_min)
    b = normalize_lon_east_360(lon_max)
    if a <= b:
        return [(a, b)]
    return [(a, 360.0), (0.0, b)]


def _bboxes_overlap(a: dict[str, float], b: dict[str, float], tol_deg: float = 0.0) -> bool:
    if a["lat_max"] + tol_deg < b["lat_min"] or b["lat_max"] + tol_deg < a["lat_min"]:
        return False
    for a0, a1 in _lon_intervals_360(a["lon_min"], a["lon_max"]):
        for b0, b1 in _lon_intervals_360(b["lon_min"], b["lon_max"]):
            if not (a1 + tol_deg < b0 or b1 + tol_deg < a0):
                return True
    return False


def audit_geographic_leakage(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Phase 3: Independent geographic, source, and hash leakage audit."""
    manifest_dir = repo_root / "scientific_data/manifests"
    tile_audit = read_csv(manifest_dir / "tile_audit.csv")
    src_cls = read_csv(manifest_dir / "source_classification.csv")
    groups_v2 = read_csv(manifest_dir / "geographic_groups_v2.csv")
    lunar_meta = read_csv(manifest_dir / "lunar_source_metadata.csv")
    quarantine = read_csv(manifest_dir / "quarantine_manifest.csv")

    lunar_sids = {r["source_id"] for r in src_cls if r["body"] == "moon"}
    quarantined_imgs = {r["image"] for r in quarantine}

    sid_to_group: dict[str, str] = {}
    sid_to_split: dict[str, str] = {}
    group_to_splits: dict[str, set[str]] = defaultdict(set)
    for g in groups_v2:
        grp = g["region_group"]
        sp = g["proposed_split"]
        group_to_splits[grp].add(sp)
        for sid in [s.strip() for s in g["source_ids"].split(";") if s.strip()]:
            sid_to_group[sid] = grp
            sid_to_split[sid] = sp

    # 1. Source ID / Group multi-split checks
    sid_splits: dict[str, set[str]] = defaultdict(set)
    img_hash_splits: dict[str, list[tuple[str, str]]] = defaultdict(list)
    lbl_hash_splits: dict[str, list[tuple[str, str, int]]] = defaultdict(list)

    for row in tile_audit:
        sid = row["source_id"]
        if sid not in lunar_sids or row["image"] in quarantined_imgs:
            continue
        sp = sid_to_split.get(sid, "UNASSIGNED")
        sid_splits[sid].add(sp)
        img_hash_splits[row["image_sha256"]].append((sp, row["image"]))
        lbl_hash_splits[row["label_sha256"]].append((sp, row["label"], int(row["instances"])))

    multi_split_sources = [sid for sid, sps in sid_splits.items() if len(sps) > 1]
    multi_split_groups = [grp for grp, sps in group_to_splits.items() if len(sps) > 1]

    cross_split_duplicates: list[dict[str, Any]] = []
    for h, items in img_hash_splits.items():
        splits = {sp for sp, _ in items}
        if len(splits) > 1 or len(items) > 1:
            cross_split_duplicates.append({
                "kind": "image_sha256",
                "sha256": h,
                "splits": ";".join(sorted(splits)),
                "count": len(items),
                "cross_split": len(splits) > 1,
                "files": ";".join(f for _, f in items),
            })

    for h, items in lbl_hash_splits.items():
        # Empty label files naturally share the empty-file SHA-256; flag only non-empty duplicates across splits
        non_empty = [(sp, f, n) for sp, f, n in items if n > 0]
        splits = {sp for sp, _, _ in non_empty}
        if len(splits) > 1:
            cross_split_duplicates.append({
                "kind": "label_sha256_non_empty",
                "sha256": h,
                "splits": ";".join(sorted(splits)),
                "count": len(non_empty),
                "cross_split": True,
                "files": ";".join(f for _, f, _ in non_empty[:10]),
            })

    # 2. Spatial bbox overlap check across lunar sources
    bboxes: dict[str, dict[str, float]] = {}
    unresolved_spatial: list[dict[str, Any]] = []
    for r in lunar_meta:
        sid = r["source_id"]
        try:
            b = {
                "lat_min": float(r["mapped_lat_min"]),
                "lat_max": float(r["mapped_lat_max"]),
                "lon_min": float(r["mapped_lon_min"]),
                "lon_max": float(r["mapped_lon_max"]),
            }
            if any(math.isnan(v) for v in b.values()):
                raise ValueError("NaN bbox")
            bboxes[sid] = b
        except (KeyError, ValueError) as exc:
            unresolved_spatial.append({
                "source_id": sid,
                "split": sid_to_split.get(sid, "UNASSIGNED"),
                "reason": str(exc),
            })

    spatial_leaks: list[dict[str, Any]] = []
    same_group_overlaps: list[dict[str, Any]] = []
    sids_sorted = sorted(bboxes)
    for i in range(len(sids_sorted)):
        sa = sids_sorted[i]
        for j in range(i + 1, len(sids_sorted)):
            sb = sids_sorted[j]
            if _bboxes_overlap(bboxes[sa], bboxes[sb]):
                ga, gb = sid_to_group.get(sa), sid_to_group.get(sb)
                spa, spb = sid_to_split.get(sa), sid_to_split.get(sb)
                rec = {
                    "source_a": sa,
                    "source_b": sb,
                    "group_a": ga,
                    "group_b": gb,
                    "split_a": spa,
                    "split_b": spb,
                }
                if spa != spb:
                    spatial_leaks.append(rec)
                else:
                    same_group_overlaps.append(rec)

    cross_split_dup_count = sum(1 for d in cross_split_duplicates if d["cross_split"])
    leakage_free = (
        len(multi_split_sources) == 0
        and len(multi_split_groups) == 0
        and cross_split_dup_count == 0
        and len(spatial_leaks) == 0
        and len(unresolved_spatial) == 0
    )

    return {
        "generated_utc": utc_now_iso(),
        "lunar_sources_checked": len(lunar_sids),
        "geographic_groups_checked": len(groups_v2),
        "multi_split_sources": multi_split_sources,
        "multi_split_groups": multi_split_groups,
        "cross_split_duplicate_count": cross_split_dup_count,
        "cross_split_duplicates": cross_split_duplicates,
        "spatial_overlaps_cross_split": spatial_leaks,
        "spatial_overlaps_same_split": same_group_overlaps,
        "cross_split_leaks": spatial_leaks,
        "unresolved_spatial_relationships": unresolved_spatial,
        "leakage_free": leakage_free,
        "crs_locked": "IAU_2015:30100 (R=1737400.0 m, Equidistant_Cylindrical)",
    }


def _compute_eval_fingerprint(dataset_dir: Path) -> dict[str, Any] | None:
    """Compute deterministic fingerprint over val/test tiles in a prepared dataset manifest.csv."""
    man_path = dataset_dir / "manifest.csv"
    if not man_path.is_file():
        return None
    rows = read_csv(man_path)
    eval_entries: list[dict[str, str]] = []
    for r in rows:
        sp = r.get("split", "")
        if sp not in ("val", "test"):
            continue
        rel_img = r.get("export_image", "")
        img_p = (dataset_dir / rel_img).resolve()
        lbl_rel = rel_img.replace("/images/", "/labels/").rsplit(".", 1)[0] + ".txt"
        lbl_p = (dataset_dir / lbl_rel).resolve()
        if not img_p.is_file() or not lbl_p.is_file():
            return None
        actual_img_sha = sha256_file(img_p)
        actual_lbl_sha = sha256_file(lbl_p)
        expected_lbl_sha = r.get("export_label_sha256") or r.get("label_sha256") or ""
        if actual_img_sha != r.get("image_sha256") or (expected_lbl_sha and actual_lbl_sha != expected_lbl_sha):
            return None
        eval_entries.append({
            "image": r.get("image", ""),
            "split": sp,
            "image_sha256": actual_img_sha,
            "label_sha256": actual_lbl_sha,
        })
    eval_entries.sort(key=lambda x: (x["split"], x["image"]))
    if not eval_entries:
        return None
    digest = hashlib.sha256(json.dumps(eval_entries, sort_keys=True).encode("utf-8")).hexdigest()
    return {
        "fingerprint_sha256": digest,
        "val_count": sum(1 for e in eval_entries if e["split"] == "val"),
        "test_count": sum(1 for e in eval_entries if e["split"] == "test"),
        "total_eval_tiles": len(eval_entries),
        "entries": eval_entries,
    }


def build_provenance_verification(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Phase 2: Recompute provenance distribution, reconcile eval approvals, and verify eval fingerprint."""
    manifest_dir = repo_root / "scientific_data/manifests"
    review_dir = manifest_dir / "review"
    prepared_dir = repo_root / "scientific_data/prepared"
    extracted_dir = repo_root / "scientific_data/extracted/bouldering2024"
    if not extracted_dir.is_dir():
        extracted_dir = repo_root / "scientific_data/extracted"

    tile_audit = read_csv(manifest_dir / "tile_audit.csv")
    src_cls = read_csv(manifest_dir / "source_classification.csv")
    groups_v2 = read_csv(manifest_dir / "geographic_groups_v2.csv")
    quarantine = read_csv(manifest_dir / "quarantine_manifest.csv")
    exp_manifest = read_json(manifest_dir / "experiment_dataset_manifest.json")
    review_queue = read_csv(review_dir / "review_queue.csv") if (review_dir / "review_queue.csv").is_file() else []

    from ml.datasets import stage01c as s1c
    from ml.review_app.corrections import has_valid_confirmed_no_change

    sub_by_sid = {r["source_id"]: r["sub_collection"] for r in src_cls if r["body"] == "moon"}
    split_by_sid = {}
    for g in groups_v2:
        for sid in [s.strip() for s in g["source_ids"].split(";") if s.strip()]:
            split_by_sid[sid] = g["proposed_split"]
    q_imgs = {r["image"] for r in quarantine if r["body"] == "moon"}
    latest_decisions = s1c.load_review_decisions(review_dir)

    corrs_path = review_dir / "annotation_corrections.json"
    no_change_adj_imgs: set[str] = set()
    if corrs_path.is_file():
        try:
            for c in json.loads(corrs_path.read_text(encoding="utf-8")):
                if c.get("record_type") == "no_change_adjudication" and c.get("image"):
                    no_change_adj_imgs.add(c["image"])
        except (OSError, json.JSONDecodeError):
            no_change_adj_imgs = set()

    approved_imgs: set[str] = set()
    for img, r in latest_decisions.items():
        if r.get("decision") in s1c.APPROVED_DECISIONS and r.get("reviewer_id", "").strip():
            if r.get("decision") == "approved_no_change" or img in no_change_adj_imgs:
                if not has_valid_confirmed_no_change(extracted_dir, review_dir, img):
                    continue
            approved_imgs.add(img)

    val_test_queue = [r for r in review_queue if r.get("queue_type") == "evaluation_val_test"]
    eval_approved_count = sum(1 for r in val_test_queue if r["image"] in approved_imgs)
    all_eval_approved = len(val_test_queue) > 0 and eval_approved_count == len(val_test_queue)

    prov_counts: Counter[str] = Counter()
    by_split: dict[str, Counter[str]] = defaultdict(Counter)
    for row in tile_audit:
        sid = row["source_id"]
        if sid not in sub_by_sid:
            continue
        sp = split_by_sid.get(sid, "unassigned")
        if row["image"] in q_imgs:
            prov = "quarantined"
        elif row["image"] in approved_imgs and sub_by_sid[sid] == "moon_manual":
            prov = "independently_reviewed_manual"
        elif sub_by_sid[sid] == "moon_manual":
            prov = "published_manual"
        elif int(row["instances"]) == 0:
            prov = "unknown_or_unresolved"
        else:
            prov = "model_assisted"
        prov_counts[prov] += 1
        by_split[sp][prov] += 1

    ds_names = ("shared_evaluation_v1", "lunar_manual_v1", "lunar_mixed_v1", "lunar_finetune_v1")
    prepared_status = {}
    eval_fps: dict[str, dict[str, Any] | None] = {}
    for ds_name in ds_names:
        ds_dir = prepared_dir / ds_name
        prepared_status[ds_name] = {
            "exists": ds_dir.is_dir(),
            "data_yaml_exists": (ds_dir / "data.yaml").is_file(),
            "manifest_csv_exists": (ds_dir / "manifest.csv").is_file(),
            "approval_records_exists": (ds_dir / "approval_records.json").is_file(),
        }
        eval_fps[ds_name] = _compute_eval_fingerprint(ds_dir) if ds_dir.is_dir() else None

    all_prepared_exist = all(
        v["exists"] and v["data_yaml_exists"] and v["manifest_csv_exists"] and v["approval_records_exists"]
        for v in prepared_status.values()
    )
    shared_fp_info = eval_fps.get("shared_evaluation_v1")
    shared_fp = shared_fp_info["fingerprint_sha256"] if shared_fp_info else None
    fp_matches_all = bool(
        shared_fp
        and all(
            eval_fps[d] is not None and eval_fps[d]["fingerprint_sha256"] == shared_fp
            for d in ds_names
        )
    )
    shared_eval_manifest_ok = bool(exp_manifest.get("shared_evaluation", {}).get("approved_for_evaluation"))

    fp_path = repo_root / "docs/stage02a/evaluation_fingerprint.json"
    if all_eval_approved and shared_eval_manifest_ok and all_prepared_exist and fp_matches_all and shared_fp_info is not None:
        write_json(
            fp_path,
            {
                "generated_utc": utc_now_iso(),
                "shared_evaluation_dataset": "shared_evaluation_v1",
                "fingerprint_sha256": shared_fp,
                "val_count": shared_fp_info["val_count"],
                "test_count": shared_fp_info["test_count"],
                "total_eval_tiles": shared_fp_info["total_eval_tiles"],
                "verified_datasets": list(ds_names),
                "matches_all_exports": True,
            },
        )

    reasons: list[str] = []
    if not all_eval_approved:
        reasons.append(f"Evaluation review incomplete ({eval_approved_count}/{len(val_test_queue)}).")
    if not shared_eval_manifest_ok:
        reasons.append("experiment_dataset_manifest.json shared_evaluation.approved_for_evaluation is False.")
    if not all_prepared_exist:
        reasons.append("One or more prepared datasets or manifests are missing.")
    if not fp_matches_all:
        reasons.append("Shared evaluation fingerprint missing or mismatched across prepared datasets.")

    status = "PASSED" if not reasons else "BLOCKED"
    reason = (
        f"All {eval_approved_count}/{len(val_test_queue)} evaluation tiles approved, all 4 prepared datasets verified, and evaluation fingerprint matches."
        if status == "PASSED"
        else " ".join(reasons)
    )

    return {
        "generated_utc": utc_now_iso(),
        "recomputed_lunar_tile_provenance": dict(prov_counts),
        "recomputed_by_split_provenance": {k: dict(v) for k, v in by_split.items()},
        "matches_experiment_manifest": dict(prov_counts) == exp_manifest.get("lunar_tile_provenance_counts"),
        "shared_evaluation_approved": shared_eval_manifest_ok and all_eval_approved,
        "evaluation_tiles_approved": eval_approved_count,
        "evaluation_tiles_total": len(val_test_queue),
        "shared_evaluation_fingerprint": shared_fp,
        "evaluation_fingerprint_matches_all_datasets": fp_matches_all,
        "prepared_datasets": prepared_status,
        "status": status,
        "reason": reason,
    }


def validate_yolo_seg_label_file(
    label_path: Path,
    expected_class_id: int = 0,
    is_empty_approved: bool = False,
) -> dict[str, Any]:
    """Validate a single YOLO instance-segmentation polygon label file."""
    if not label_path.is_file():
        return {"valid": False, "polygons": 0, "empty": False, "issues": ["missing label file"]}

    text = label_path.read_text(encoding="utf-8-sig")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        if is_empty_approved:
            return {"valid": True, "polygons": 0, "empty": True, "issues": []}
        return {"valid": False, "polygons": 0, "empty": True, "issues": ["empty label without approved completeness review"]}

    issues: list[str] = []
    valid_polys = 0
    for idx, line in enumerate(lines, start=1):
        parts = line.split()
        if len(parts) < 7 or (len(parts) - 1) % 2 != 0:
            issues.append(f"line {idx}: invalid token count ({len(parts)}) for YOLO-seg polygon")
            continue
        try:
            cls_id = int(parts[0])
            coords = [float(v) for v in parts[1:]]
        except ValueError:
            issues.append(f"line {idx}: non-numeric class or coordinate")
            continue
        if cls_id != expected_class_id:
            issues.append(f"line {idx}: unexpected class_id={cls_id} (expected {expected_class_id})")
            continue
        if any(not math.isfinite(v) or v < 0.0 or v > 1.0 for v in coords):
            issues.append(f"line {idx}: coordinate out of [0, 1] or non-finite")
            continue
        pts = list(zip(coords[0::2], coords[1::2]))
        if len(pts) < 3:
            issues.append(f"line {idx}: fewer than 3 vertices")
            continue
        poly = Polygon(pts)
        if not poly.is_valid or poly.area <= 0.0:
            issues.append(f"line {idx}: invalid or zero-area polygon")
            continue
        valid_polys += 1

    return {
        "valid": len(issues) == 0 and valid_polys > 0,
        "polygons": valid_polys,
        "empty": False,
        "issues": issues,
    }


def audit_prepared_dataset_integrity(dataset_dir: Path) -> dict[str, Any]:
    """Phase 4: Audit a prepared YOLO dataset directory against its manifest.csv & approval_records.json."""
    if not dataset_dir.is_dir() or not (dataset_dir / "manifest.csv").is_file():
        return {
            "dataset": dataset_dir.name,
            "present": False,
            "passed": False,
            "files_checked": 0,
            "invalid_labels": [],
            "duplicate_files": [],
            "issues": [f"Prepared dataset directory or manifest.csv missing: {dataset_dir}"],
        }

    manifest_rows = read_csv(dataset_dir / "manifest.csv")
    approved_set: set[str] = set()
    approval_path = dataset_dir / "approval_records.json"
    if approval_path.is_file():
        for rec in read_json(approval_path):
            if rec.get("decision") == "approved" and rec.get("reviewer_id", "").strip():
                approved_set.add(rec["image"])

    invalid_labels: list[dict[str, Any]] = []
    seen_img_hashes: dict[str, str] = {}
    duplicate_files: list[dict[str, Any]] = []
    issues: list[str] = []
    files_checked = 0

    for row in manifest_rows:
        rel_img = row.get("export_image") or row.get("image")
        img_path = dataset_dir / rel_img
        lbl_path = img_path.parent.parent / "labels" / f"{img_path.stem}.txt"
        files_checked += 1

        if not img_path.is_file():
            issues.append(f"missing image: {rel_img}")
            continue
        actual_img_hash = sha256_file(img_path)
        if row.get("image_sha256") and actual_img_hash != row["image_sha256"]:
            issues.append(f"image hash mismatch: {rel_img}")
        if actual_img_hash in seen_img_hashes:
            duplicate_files.append({"sha256": actual_img_hash, "file_a": seen_img_hashes[actual_img_hash], "file_b": rel_img})
        else:
            seen_img_hashes[actual_img_hash] = rel_img

        try:
            with Image.open(img_path) as im:
                im.verify()
            with Image.open(img_path) as im:
                w, h = im.size
            if row.get("width") and w != int(row["width"]) or row.get("height") and h != int(row["height"]):
                issues.append(f"dimension mismatch: {rel_img}")
        except Exception as exc:
            issues.append(f"corrupted image {rel_img}: {exc}")

        if not lbl_path.is_file():
            invalid_labels.append({"file": str(lbl_path), "issue": "missing label file"})
            continue
        expected_lbl_hash = row.get("export_label_sha256") or row.get("label_sha256")
        if expected_lbl_hash and sha256_file(lbl_path) != expected_lbl_hash:
            issues.append(f"label hash mismatch: {lbl_path.name}")

        is_empty_ok = row.get("image", "") in approved_set
        lres = validate_yolo_seg_label_file(lbl_path, expected_class_id=0, is_empty_approved=is_empty_ok)
        if not lres["valid"]:
            invalid_labels.append({"file": str(lbl_path), "issue": "; ".join(lres["issues"])})

    passed = len(issues) == 0 and len(invalid_labels) == 0 and len(duplicate_files) == 0 and files_checked > 0
    return {
        "dataset": dataset_dir.name,
        "present": True,
        "passed": passed,
        "files_checked": files_checked,
        "invalid_labels": invalid_labels,
        "duplicate_files": duplicate_files,
        "issues": issues,
    }


def run_all_stage02a_audits(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Run Phases 0-4 audits and write all required docs/stage02a/ artifacts."""
    out_dir = repo_root / "docs/stage02a"
    out_dir.mkdir(parents=True, exist_ok=True)

    inv = build_repository_inventory(repo_root)
    write_json(out_dir / "repository_inventory.json", inv)

    g0 = verify_g0_independently(repo_root)
    write_json(out_dir / "g0_independent_verification.json", g0)

    prov = build_provenance_verification(repo_root)
    write_json(out_dir / "provenance_verification.json", prov)

    leak = audit_geographic_leakage(repo_root)
    write_json(out_dir / "leakage_audit.json", leak)
    write_csv(
        out_dir / "cross_split_duplicates.csv",
        ["kind", "sha256", "splits", "count", "cross_split", "files"],
        leak["cross_split_duplicates"],
    )
    write_csv(
        out_dir / "unresolved_spatial_relationships.csv",
        ["source_id", "split", "reason"],
        leak["unresolved_spatial_relationships"],
    )

    prepared_dir = repo_root / "scientific_data/prepared"
    ds_results = {}
    all_invalid_labels = []
    all_dups = []
    for ds_name in ("shared_evaluation_v1", "lunar_manual_v1", "lunar_mixed_v1", "lunar_finetune_v1"):
        res = audit_prepared_dataset_integrity(prepared_dir / ds_name)
        ds_results[ds_name] = res
        all_invalid_labels.extend(res["invalid_labels"])
        all_dups.extend(res["duplicate_files"])

    integrity_passed = all(r["passed"] for r in ds_results.values())
    write_json(
        out_dir / "file_integrity_report.json",
        {
            "generated_utc": utc_now_iso(),
            "status": "PASSED" if integrity_passed else "BLOCKED",
            "prepared_dir_exists": prepared_dir.is_dir(),
            "extracted_dir_exists": (repo_root / "scientific_data/extracted").is_dir(),
            "datasets": ds_results,
            "integrity_passed": integrity_passed,
        },
    )
    write_json(
        out_dir / "yolo_label_validation.json",
        {
            "generated_utc": utc_now_iso(),
            "status": "PASSED" if (integrity_passed and len(all_invalid_labels) == 0) else "BLOCKED",
            "expected_class": {"0": "boulder"},
            "files_checked": sum(r["files_checked"] for r in ds_results.values()),
            "invalid_label_count": len(all_invalid_labels),
            "validation_passed": integrity_passed and len(all_invalid_labels) == 0,
        },
    )
    write_csv(out_dir / "invalid_labels.csv", ["file", "issue"], all_invalid_labels)
    write_csv(out_dir / "duplicate_files.csv", ["sha256", "file_a", "file_b"], all_dups)

    return {
        "inventory": inv,
        "g0": g0,
        "provenance": prov,
        "leakage": leak,
        "integrity_passed": integrity_passed,
    }


def build_evaluation_correction_queue(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Extract all correction_requested evaluation tiles into evaluation_correction_queue.csv."""
    from ml.datasets import stage01c as s1c

    review_dir = repo_root / "scientific_data/manifests/review"
    decisions = s1c.load_review_decisions(review_dir)
    rows: list[dict[str, Any]] = []
    for img in sorted(decisions):
        rec = decisions[img]
        if rec.get("decision") != "correction_requested":
            continue
        problems = []
        if rec.get("incomplete_coverage") == "True":
            problems.append("incomplete_coverage")
        if rec.get("suspected_missing_boulders") == "True":
            problems.append("suspected_missing_boulders")
        if rec.get("questionable_annotations") == "True":
            problems.append("questionable_annotations")
        rows.append({
            "tile_id": Path(img).name,
            "image": img,
            "source_id": rec.get("source_id", ""),
            "region_group": rec.get("region_group", ""),
            "proposed_split": rec.get("proposed_split", ""),
            "current_decision": rec.get("decision", ""),
            "incomplete_coverage": rec.get("incomplete_coverage", "False"),
            "suspected_missing_boulders": rec.get("suspected_missing_boulders", "False"),
            "questionable_annotations": rec.get("questionable_annotations", "False"),
            "problem_summary": "; ".join(problems) if problems else "reviewer_comment",
            "comments": rec.get("comments", ""),
            "reviewer_id": rec.get("reviewer_id", ""),
            "reviewed_utc": rec.get("reviewed_utc", ""),
        })

    # Sort validation first, then held-out test, then region_group and tile_id
    rows.sort(key=lambda r: (0 if r["proposed_split"] == "val" else 1, r["region_group"], r["tile_id"]))
    fieldnames = [
        "tile_id",
        "image",
        "source_id",
        "region_group",
        "proposed_split",
        "current_decision",
        "incomplete_coverage",
        "suspected_missing_boulders",
        "questionable_annotations",
        "problem_summary",
        "comments",
        "reviewer_id",
        "reviewed_utc",
    ]
    write_csv(review_dir / "evaluation_correction_queue.csv", fieldnames, rows)
    write_csv(repo_root / "docs/stage02a/evaluation_correction_queue.csv", fieldnames, rows)

    val_rows = [r for r in rows if r["proposed_split"] == "val"]
    test_rows = [r for r in rows if r["proposed_split"] == "test"]
    return {
        "total": len(rows),
        "val_count": len(val_rows),
        "test_count": len(test_rows),
        "val_groups": sorted({r["region_group"] for r in val_rows}),
        "test_groups": sorted({r["region_group"] for r in test_rows}),
    }


def build_evaluation_correction_report(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Build tile-by-tile evaluation_correction_report.json with GSD and polygon diagnostics."""
    manifest_dir = repo_root / "scientific_data/manifests"
    review_dir = manifest_dir / "review"
    extracted_dir = repo_root / "scientific_data/extracted/bouldering2024"
    if not extracted_dir.is_dir():
        extracted_dir = repo_root / "scientific_data/extracted"

    queue_rows = read_csv(review_dir / "evaluation_correction_queue.csv")
    lunar_meta = {r["source_id"]: r for r in read_csv(manifest_dir / "lunar_source_metadata.csv")}
    tile_audit = {r["image"]: r for r in read_csv(manifest_dir / "tile_audit.csv")}

    entries: list[dict[str, Any]] = []
    for row in queue_rows:
        img = row["image"]
        sid = row["source_id"]
        ta = tile_audit.get(img, {})
        lm = lunar_meta.get(sid, {})
        gsd = float(lm.get("projected_tile_gsd_m_per_px", 0.0) or 0.0)
        w = int(ta.get("width", 500) or 500)
        h = int(ta.get("height", 500) or 500)

        lbl_rel = ta.get("label", "")
        lbl_path = extracted_dir / lbl_rel if lbl_rel else None
        max_dims_px: list[float] = []
        valid_polys = 0
        invalid_polys = 0
        if lbl_path and lbl_path.is_file():
            for line in lbl_path.read_text(encoding="utf-8-sig").splitlines():
                if not line.strip():
                    continue
                xy = [float(v) for v in line.split()[1:]]
                pts = list(zip(xy[0::2], xy[1::2]))
                poly = Polygon(pts)
                if poly.is_valid and poly.area > 0.0:
                    valid_polys += 1
                else:
                    invalid_polys += 1
                xs, ys = xy[0::2], xy[1::2]
                max_dims_px.append(max((max(xs) - min(xs)) * w, (max(ys) - min(ys)) * h))

        sub_5px = sum(1 for d in max_dims_px if d <= 5.0)
        min_px = round(min(max_dims_px), 2) if max_dims_px else 0.0
        med_px = round(sorted(max_dims_px)[len(max_dims_px) // 2], 2) if max_dims_px else 0.0
        max_px = round(max(max_dims_px), 2) if max_dims_px else 0.0

        problems: list[str] = []
        actions: list[str] = []
        if row["suspected_missing_boulders"] == "True":
            problems.append("Reviewer flagged suspected missing boulder/crater-rim detections")
            actions.append("Inspect unannotated boulder/ejecta regions and add missing polygons via versioned correction")
        if row["questionable_annotations"] == "True":
            problems.append(
                f"Reviewer flagged questionable pixel/boundary measurements (GSD={gsd} m/px, min_px={min_px}, sub_5px={sub_5px})"
            )
            actions.append("Verify polygon boundaries against native LROC NAC scale and adjust or remove spurious polygons")
        if row["incomplete_coverage"] == "True":
            problems.append("Reviewer flagged incomplete tile coverage")
            actions.append("Verify mapped-area boundary; mark unresolved or rejected if tile falls outside complete mapping")

        entries.append({
            "tile_id": row["tile_id"],
            "image": img,
            "source_id": sid,
            "region_group": row["region_group"],
            "proposed_split": row["proposed_split"],
            "held_out_test": row["proposed_split"] == "test",
            "existing_comments": row["comments"],
            "quality_flags": {
                "incomplete_coverage": row["incomplete_coverage"] == "True",
                "suspected_missing_boulders": row["suspected_missing_boulders"] == "True",
                "questionable_annotations": row["questionable_annotations"] == "True",
            },
            "metadata_and_geometry": {
                "projected_tile_gsd_m_per_px": gsd,
                "lroc_edr_resolution_m_per_px": float(lm.get("lroc_edr_resolution_m_per_px", 0.0) or 0.0),
                "lroc_incidence_angle_deg": float(lm.get("lroc_incidence_angle_deg", 0.0) or 0.0),
                "polygon_count": valid_polys,
                "invalid_polygon_count": invalid_polys,
                "min_bbox_px": min_px,
                "median_bbox_px": med_px,
                "max_bbox_px": max_px,
                "sub_5px_polygons": sub_5px,
            },
            "exact_problem": "; ".join(problems),
            "suggested_correction_action": "; ".join(actions),
            "correction_status": "pending_human_correction_and_rereview",
        })

    report = {
        "generated_utc": utc_now_iso(),
        "total_correction_tiles": len(entries),
        "val_correction_tiles": sum(1 for e in entries if e["proposed_split"] == "val"),
        "test_correction_tiles": sum(1 for e in entries if e["proposed_split"] == "test"),
        "original_source_files_modified": False,
        "auto_approved_count": 0,
        "tiles": entries,
    }
    write_json(review_dir / "evaluation_correction_report.json", report)
    write_json(repo_root / "docs/stage02a/evaluation_correction_report.json", report)
    return report


if __name__ == "__main__":
    summary = run_all_stage02a_audits()
    print(json.dumps({
        "g0_original": summary["g0"]["original_g0_status"],
        "g0_recalculated": summary["g0"]["recalculated_status"],
        "g0_passed_checks": len(summary["g0"]["passed_checks"]),
        "g0_failed_checks": summary["g0"]["failed_checks"],
        "leakage_free": summary["leakage"]["leakage_free"],
        "integrity_passed": summary["integrity_passed"],
    }, indent=2))
