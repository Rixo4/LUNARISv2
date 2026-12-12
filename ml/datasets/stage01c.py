"""Stage 01C: v2 geographic split optimization, provenance separation, review queues,
experiment manifests, strengthened YOLO export gate, and final G0 readiness check.

Run from the repository root:
    .\\.venv\\Scripts\\python.exe -m ml.datasets.stage01c
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from shapely.geometry import Polygon

from ml.datasets import stage01 as s1
from ml.datasets import stage01b as s1b

MANIFEST_DIR = s1b.MANIFEST_DIR
META_DIR = s1b.META_DIR
EXTRACTED_DIR = s1b.EXTRACTED_DIR
PREPARED_BASE = Path("scientific_data/prepared")
REVIEW_DIR = MANIFEST_DIR / "review"
APOLLO17_DIR = Path("scientific_data/sample_regions/apollo17")

PROVENANCE_CATEGORIES = (
    "published_manual",
    "independently_reviewed_manual",
    "model_assisted",
    "unknown_or_unresolved",
    "quarantined",
)

REVIEW_QUEUE_FIELDS = [
    "queue_id",
    "queue_type",
    "eval_core_subset",
    "priority_rank",
    "priority_score",
    "priority_reasons",
    "image",
    "label",
    "source_id",
    "region_group",
    "proposed_split",
    "sub_collection",
    "provenance_category",
    "gsd_m_per_px",
    "instances",
    "min_bbox_px",
    "median_bbox_px",
    "density_per_100m2",
    "img_mean_dn",
    "img_std_dn",
    "dark_shadow_frac",
    "raw_mapped_evidence",
]

REVIEW_DECISION_FIELDS = [
    "image",
    "source_id",
    "region_group",
    "proposed_split",
    "decision",
    "incomplete_coverage",
    "suspected_missing_boulders",
    "questionable_annotations",
    "reviewer_id",
    "reviewed_utc",
    "comments",
]


def _group_tile_metrics(
    extracted_root: Path,
    tile_rows: list[dict[str, str]],
    lunar_meta_map: dict[str, dict[str, Any]],
    quarantined: set[str],
    group_by_sid: dict[str, str],
) -> dict[str, dict[str, Any]]:
    """Compute exact per-group resolution, boulder size, density, and instance metrics."""
    per_group: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "tiles": 0,
            "instances": 0,
            "bbox_px": [],
            "densities": [],
            "gsds": set(),
        }
    )
    for row in tile_rows:
        sid = row["source_id"]
        if sid not in group_by_sid or row["image"] in quarantined:
            continue
        grp = group_by_sid[sid]
        gsd = float(lunar_meta_map[sid]["projected_tile_gsd_m_per_px"])
        w, h = int(row["width"]), int(row["height"])
        inst = int(row["instances"])
        g = per_group[grp]
        g["tiles"] += 1
        g["instances"] += inst
        g["gsds"].add(gsd)
        area_m2 = (w * gsd) * (h * gsd)
        if area_m2 > 0:
            g["densities"].append(inst / (area_m2 / 100.0))

        lbl_path = extracted_root / row["label"]
        for line in lbl_path.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            xy = [float(v) for v in line.split()[1:]]
            xs, ys = xy[::2], xy[1::2]
            g["bbox_px"].append(max((max(xs) - min(xs)) * w, (max(ys) - min(ys)) * h))

    summary = {}
    for grp, g in per_group.items():
        bpx = sorted(g["bbox_px"])
        dens = sorted(g["densities"])
        summary[grp] = {
            "tiles": g["tiles"],
            "instances": g["instances"],
            "gsd": sorted(g["gsds"])[0],
            "median_bbox_px": round(bpx[len(bpx) // 2], 3) if bpx else 0.0,
            "median_density_100m2": round(dens[len(dens) // 2], 5) if dens else 0.0,
        }
    return summary


def optimize_geographic_split_v2(
    extracted_root: Path,
    manifest_dir: Path,
    meta_dir: Path,
    seed: int = 42,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Task 1: Re-allocate the 13 exclusively manual lunar groups to 7 train / 3 val / 3 test."""
    groups_v1 = s1b._read_csv(manifest_dir / "geographic_groups.csv")
    split_v1 = s1b._read_json(manifest_dir / "split_validation_report.json")
    tile_rows = s1b._read_csv(manifest_dir / "tile_audit.csv")
    quarantine_rows = s1b._read_csv(manifest_dir / "quarantine_manifest.csv")
    quarantined = {r["image"] for r in quarantine_rows if r["action"].startswith("quarantine")}
    lunar_meta_list = s1b._read_csv(manifest_dir / "lunar_source_metadata.csv")
    lunar_meta_map = {r["source_id"]: r for r in lunar_meta_list}

    group_by_sid: dict[str, str] = {}
    for g in groups_v1:
        for sid in [s.strip() for s in g["source_ids"].split(";")]:
            group_by_sid[sid] = g["region_group"]

    metrics = _group_tile_metrics(extracted_root, tile_rows, lunar_meta_map, quarantined, group_by_sid)

    coldspot_groups = [g for g in groups_v1 if g["provenance_tier"] != "author_manual_unreviewed"]
    manual_groups = [g for g in groups_v1 if g["provenance_tier"] == "author_manual_unreviewed"]

    # Deterministic seeded shuffle for tie-breaking before exhaustive 7/3/3 search
    rng = random.Random(seed)
    manual_shuffled = list(manual_groups)
    rng.shuffle(manual_shuffled)

    # Precompute fast attributes for the 13 manual groups
    m_info = []
    for g in manual_shuffled:
        rg = g["region_group"]
        mt = metrics[rg]
        lat_mid = (float(g["lat_min"]) + float(g["lat_max"])) / 2.0
        lon_mid = (float(g["lon_min"]) + float(g["lon_max"])) / 2.0
        m_info.append({
            "group": g,
            "rg": rg,
            "tiles": int(g["clean_tile_count"]),
            "instances": int(g["valid_instances"]),
            "gsd": mt["gsd"],
            "lat": lat_mid,
            "lon": lon_mid,
            "med_px": mt["median_bbox_px"],
            "med_dens": mt["median_density_100m2"],
        })

    n_m = len(m_info)
    total_m_tiles = sum(x["tiles"] for x in m_info)
    total_m_inst = sum(x["instances"] for x in m_info)

    # If fewer than 9 manual groups (e.g. small test fixture), proportionally allocate;
    # for the real 13 manual groups, enforce exact 7 / 3 / 3 partition.
    if n_m >= 9:
        val_k = 3
        test_k = 3
    else:
        val_k = max(1, n_m // 4)
        test_k = max(1, n_m // 4)

    all_idx = set(range(n_m))
    best_score = float("inf")
    best_assign: tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]] | None = None

    for val_idx in itertools.combinations(range(n_m), val_k):
        rem = sorted(all_idx - set(val_idx))
        for test_idx in itertools.combinations(rem, test_k):
            train_idx = tuple(sorted(all_idx - set(val_idx) - set(test_idx)))
            vt = sum(m_info[i]["tiles"] for i in val_idx)
            tt = sum(m_info[i]["tiles"] for i in test_idx)
            trt = sum(m_info[i]["tiles"] for i in train_idx)
            vi = sum(m_info[i]["instances"] for i in val_idx)
            ti = sum(m_info[i]["instances"] for i in test_idx)
            tri = sum(m_info[i]["instances"] for i in train_idx)

            # 1. Tile balance toward 70/15/15 of manual-only pool
            f_tr = trt / total_m_tiles
            f_val = vt / total_m_tiles
            f_te = tt / total_m_tiles
            tile_err = ((f_tr - 0.70) ** 2 + (f_val - 0.15) ** 2 + (f_te - 0.15) ** 2) * 20.0

            # 2. Instance balance between val & test, and sufficient train manual instances
            inst_balance = abs(vi - ti) / max(1, total_m_inst) * 4.0
            train_inst_pen = max(0.0, 0.40 - (tri / max(1, total_m_inst))) * 6.0

            # 3. GSD diversity (reward having both fine <=0.65 and coarser >=0.70 m/px in every split)
            gsd_pen = 0.0
            hem_pen = 0.0
            for idxs in (train_idx, val_idx, test_idx):
                gsds = [m_info[i]["gsd"] for i in idxs]
                lats = [m_info[i]["lat"] for i in idxs]
                if max(gsds) - min(gsds) < 0.25:
                    gsd_pen += 1.0
                if len(idxs) >= 2 and not (any(la >= 0 for la in lats) and any(la < 0 for la in lats)):
                    hem_pen += 0.8

            # 4. Boulder size & density representativeness vs overall manual averages
            avg_px = sum(x["med_px"] for x in m_info) / n_m
            avg_dens = sum(x["med_dens"] for x in m_info) / n_m
            size_err = sum(
                abs((sum(m_info[i]["med_px"] for i in idxs) / len(idxs)) - avg_px) / max(1.0, avg_px)
                for idxs in (train_idx, val_idx, test_idx)
            ) * 0.5
            dens_err = sum(
                abs((sum(m_info[i]["med_dens"] for i in idxs) / len(idxs)) - avg_dens) / max(0.01, avg_dens)
                for idxs in (train_idx, val_idx, test_idx)
            ) * 0.5

            score = tile_err + inst_balance + train_inst_pen + gsd_pen + hem_pen + size_err + dens_err
            if score < best_score:
                best_score = score
                best_assign = (train_idx, val_idx, test_idx)

    assert best_assign is not None
    train_idx, val_idx, test_idx = best_assign
    manual_split_by_rg = {}
    for split_name, idxs in (("train", train_idx), ("val", val_idx), ("test", test_idx)):
        for i in idxs:
            manual_split_by_rg[m_info[i]["rg"]] = split_name

    # Build v2 geographic_groups_v2.csv
    v2_rows: list[dict[str, Any]] = []
    split_tiles = Counter()
    split_groups = Counter()
    split_instances = Counter()
    manual_split_tiles = Counter()
    manual_split_groups = Counter()
    manual_split_instances = Counter()

    for g in groups_v1:
        rg = g["region_group"]
        new_g = dict(g)
        if rg in manual_split_by_rg:
            sp = manual_split_by_rg[rg]
            new_g["proposed_split"] = sp
            manual_split_tiles[sp] += int(g["clean_tile_count"])
            manual_split_groups[sp] += 1
            manual_split_instances[sp] += int(g["valid_instances"])
        else:
            sp = "train"
            new_g["proposed_split"] = sp
        split_tiles[sp] += int(g["clean_tile_count"])
        split_groups[sp] += 1
        split_instances[sp] += int(g["valid_instances"])
        v2_rows.append(new_g)

    v2_rows.sort(key=lambda r: (s1.SPLITS.index(r["proposed_split"]), r["region_group"]))
    s1.write_csv(manifest_dir / "geographic_groups_v2.csv", s1b.GEO_GROUP_FIELDS, v2_rows)

    # Update source_review.csv to reflect v2 proposed splits (still keeping provenance & coverage_review pending!)
    src_to_v2_split: dict[str, str] = {}
    for r in v2_rows:
        for sid in [s.strip() for s in r["source_ids"].split(";")]:
            src_to_v2_split[sid] = r["proposed_split"]

    rev_rows = s1b._read_csv(manifest_dir / "source_review.csv")
    for r in rev_rows:
        if r["body"] == "moon" and r["source_id"] in src_to_v2_split:
            sp = src_to_v2_split[r["source_id"]]
            r["split"] = sp
            r["review_notes"] = (
                r["review_notes"].split("proposed split=")[0].rstrip("; ")
                + f"; proposed split_v2={sp} (seed={seed})."
            )
    s1.write_csv(manifest_dir / "source_review.csv", s1.GROUP_FIELDS, rev_rows)

    total_clean = sum(split_tiles.values())
    v2_report = {
        "version": "v2",
        "seed": seed,
        "total_lunar_sources": split_v1["total_lunar_sources"],
        "total_geographic_groups": len(v2_rows),
        "leakage_free": split_v1["leakage_free"],
        "cross_split_spatial_leaks": split_v1["cross_split_spatial_leaks"],
        "coldspots_in_eval_splits": 0,
        "all_lunar_split_tile_counts": dict(split_tiles),
        "all_lunar_split_fractions": {k: round(split_tiles[k] / total_clean, 4) for k in s1.SPLITS},
        "all_lunar_split_group_counts": dict(split_groups),
        "all_lunar_split_instance_counts": dict(split_instances),
        "manual_only_split_tile_counts": dict(manual_split_tiles),
        "manual_only_split_fractions": {
            k: round(manual_split_tiles[k] / max(1, total_m_tiles), 4) for k in s1.SPLITS
        },
        "manual_only_split_group_counts": dict(manual_split_groups),
        "manual_only_split_instance_counts": dict(manual_split_instances),
        "manual_split_diversity": {
            sp: {
                "groups": [m_info[i]["rg"] for i in idxs],
                "gsd_range_m_per_px": [min(m_info[i]["gsd"] for i in idxs), max(m_info[i]["gsd"] for i in idxs)],
                "lat_range_deg": [round(min(m_info[i]["lat"] for i in idxs), 2), round(max(m_info[i]["lat"] for i in idxs), 2)],
            }
            for sp, idxs in (("train", train_idx), ("val", val_idx), ("test", test_idx))
        },
    }
    s1b._write_json(manifest_dir / "split_validation_report_v2.json", v2_report)

    comparison = {
        "v1": {
            "split_group_counts": split_v1["split_group_counts"],
            "split_tile_counts_clean": split_v1["split_tile_counts_clean"],
            "split_instance_counts": split_v1["split_instance_counts"],
            "manual_only_groups_in_train": 0,
        },
        "v2": {
            "split_group_counts": v2_report["all_lunar_split_group_counts"],
            "split_tile_counts_clean": v2_report["all_lunar_split_tile_counts"],
            "split_instance_counts": v2_report["all_lunar_split_instance_counts"],
            "manual_only_group_counts": v2_report["manual_only_split_group_counts"],
            "manual_only_tile_counts": v2_report["manual_only_split_tile_counts"],
            "manual_only_tile_fractions": v2_report["manual_only_split_fractions"],
        },
        "rationale": (
            "v1 placed 0 manual-only groups in train and only 2 groups in val. "
            "v2 allocates the 13 exclusively manual groups as 7 train / 3 val / 3 test (~70%/15%/15% of manual tiles), "
            "enabling EXP-A manual-only training while keeping all 42 coldspot-involved groups restricted to train."
        ),
    }
    s1b._write_json(manifest_dir / "split_comparison.json", comparison)
    return v2_rows, v2_report, comparison


def load_review_decisions(review_dir: Path) -> dict[str, dict[str, str]]:
    """Load persisted human tile review decisions keyed by image relative path (latest per tile)."""
    dec_path = review_dir / "review_decisions.csv"
    if not dec_path.is_file():
        return {}
    latest: dict[str, dict[str, str]] = {}
    for r in s1b._read_csv(dec_path):
        img = r.get("image")
        if not img:
            continue
        prev = latest.get(img)
        if prev is None or (r.get("reviewed_utc", "") >= prev.get("reviewed_utc", "")):
            latest[img] = r
    return latest


def append_review_decision(review_dir: Path, entry: dict[str, str]) -> None:
    """Append a single decision row to review_decisions.csv without modifying existing rows."""
    review_dir.mkdir(parents=True, exist_ok=True)
    dec_path = review_dir / "review_decisions.csv"
    write_header = not dec_path.is_file() or dec_path.stat().st_size == 0
    with dec_path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=REVIEW_DECISION_FIELDS, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        writer.writerow({k: entry.get(k, "") for k in REVIEW_DECISION_FIELDS})


def _load_no_change_records(
    review_dir: Path,
) -> tuple[set[str], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return (images_with_no_change_adj, latest_adj_by_image, latest_conf_by_image)."""
    corrs_path = review_dir / "annotation_corrections.json"
    if not corrs_path.is_file():
        return set(), {}, {}
    try:
        raw = json.loads(corrs_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set(), {}, {}
    adj_imgs: set[str] = set()
    latest_adj: dict[str, dict[str, Any]] = {}
    latest_conf: dict[str, dict[str, Any]] = {}
    for c in raw:
        img = c.get("image")
        if not img:
            continue
        rt = c.get("record_type")
        if rt == "no_change_adjudication":
            adj_imgs.add(img)
            latest_adj[img] = c
        elif rt == "no_change_confirmation":
            latest_conf[img] = c
    return adj_imgs, latest_adj, latest_conf


def _is_approved_decision_verified(
    img: str,
    dec: dict[str, str] | None,
    review_dir: Path,
    extracted_root: Path | None = None,
    no_change_cache: tuple[set[str], dict[str, dict[str, Any]], dict[str, dict[str, Any]]] | None = None,
) -> bool:
    """Verify a tile's decision is approved and, if no-change adjudicated, independently confirmed."""
    if not dec or not dec.get("reviewer_id", "").strip():
        return False
    dec_val = dec.get("decision")
    if dec_val not in APPROVED_DECISIONS:
        return False
    adj_imgs, latest_adj, latest_conf = (
        no_change_cache if no_change_cache is not None else _load_no_change_records(review_dir)
    )
    if dec_val == "approved_no_change" or img in adj_imgs:
        adj = latest_adj.get(img)
        conf = latest_conf.get(img)
        if not adj or not conf:
            return False
        if extracted_root is not None and extracted_root.is_dir():
            from ml.review_app.corrections import has_valid_confirmed_no_change

            return has_valid_confirmed_no_change(extracted_root, review_dir, img)
        return (
            conf.get("adjudication_revision") == adj.get("revision")
            and conf.get("outcome") == "approved_no_change"
            and conf.get("auth_mode") == "authenticated_session"
            and bool(str(conf.get("reviewer_id", "")).strip())
            and str(conf.get("reviewer_id", "")).strip().lower() != str(adj.get("reviewer_id", "")).strip().lower()
        )
    return True


def tile_provenance_category(
    row: dict[str, str],
    sub_collection: str,
    quarantined_set: set[str],
    decisions: dict[str, dict[str, str]],
    review_dir: Path | None = None,
    extracted_root: Path | None = None,
    no_change_cache: tuple[set[str], dict[str, dict[str, Any]], dict[str, dict[str, Any]]] | None = None,
) -> str:
    """Assign explicit provenance category without fabricating instance-level provenance."""
    img = row["image"]
    dec = decisions.get(img)
    if img in quarantined_set or (dec and dec.get("decision") == "rejected"):
        return "quarantined"
    if sub_collection == "moon_manual":
        if review_dir is not None:
            if _is_approved_decision_verified(img, dec, review_dir, extracted_root, no_change_cache):
                return "independently_reviewed_manual"
        elif dec and dec.get("decision") in APPROVED_DECISIONS and dec.get("reviewer_id"):
            return "independently_reviewed_manual"
        return "published_manual"
    if sub_collection == "coldspots":
        if int(row["instances"]) == 0:
            return "unknown_or_unresolved"
        return "model_assisted"
    return "unknown_or_unresolved"


def _coldspot_sample_qa_status(
    review_dir: Path,
    extracted_root: Path | None = None,
    no_change_cache: tuple[set[str], dict[str, dict[str, Any]], dict[str, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Verify all sampled coldspot quality-review tiles (coldspot_empty_10 & coldspot_stratified) are approved."""
    q_path = review_dir / "review_queue.csv"
    if not q_path.is_file():
        return {
            "empty_10_total": 0,
            "empty_10_approved": 0,
            "stratified_total": 0,
            "stratified_approved": 0,
            "passed": False,
        }
    queue_rows = s1b._read_csv(q_path)
    decisions = load_review_decisions(review_dir)
    if no_change_cache is None:
        no_change_cache = _load_no_change_records(review_dir)

    corrs_path = review_dir / "annotation_corrections.json"
    latest_corr_by_img: dict[str, dict[str, Any]] = {}
    if corrs_path.is_file():
        try:
            for c in json.loads(corrs_path.read_text(encoding="utf-8")):
                if c.get("record_type") == "polygon_correction" and c.get("image"):
                    latest_corr_by_img[c["image"]] = c
        except (OSError, json.JSONDecodeError):
            pass

    def _sample_ok(img: str) -> bool:
        dec = decisions.get(img)
        if not _is_approved_decision_verified(img, dec, review_dir, extracted_root, no_change_cache):
            return False
        corr = latest_corr_by_img.get(img)
        if corr is not None:
            author = str(corr.get("reviewer_id", "")).strip()
            if author and dec["reviewer_id"].strip().lower() == author.lower():
                return False
            overlay_path = (review_dir / corr["overlay_file"]).resolve()
            if not overlay_path.is_file():
                return False
            if corr.get("polygons_sha256") and s1.digest(overlay_path) != corr["polygons_sha256"]:
                return False
        return True

    empty_rows = [r for r in queue_rows if r.get("queue_type") == "coldspot_empty_10"]
    strat_rows = [r for r in queue_rows if r.get("queue_type") == "coldspot_stratified"]
    empty_app = sum(1 for r in empty_rows if _sample_ok(r["image"]))
    strat_app = sum(1 for r in strat_rows if _sample_ok(r["image"]))
    passed = (
        (len(empty_rows) + len(strat_rows)) > 0
        and empty_app == len(empty_rows)
        and strat_app == len(strat_rows)
    )
    return {
        "empty_10_total": len(empty_rows),
        "empty_10_approved": empty_app,
        "stratified_total": len(strat_rows),
        "stratified_approved": strat_app,
        "passed": passed,
    }


def is_tile_eligible_for_export(
    row: dict[str, str],
    sub_collection: str,
    split: str,
    rev_rows: dict[str, dict[str, str]],
    quarantined_set: set[str],
    decisions: dict[str, dict[str, str]],
    review_dir: Path,
    extracted_root: Path | None = None,
    no_change_cache: tuple[set[str], dict[str, dict[str, Any]], dict[str, dict[str, Any]]] | None = None,
) -> tuple[bool, str, str]:
    """Canonical Option B eligibility check. Returns (eligible, provenance_category, reason)."""
    img = row["image"]
    sid = row["source_id"]
    prov = tile_provenance_category(
        row, sub_collection, quarantined_set, decisions,
        review_dir=review_dir, extracted_root=extracted_root, no_change_cache=no_change_cache,
    )
    if img in quarantined_set or prov == "quarantined":
        return False, prov, "quarantined_or_rejected"
    if rev_rows.get(sid, {}).get("license_review") != "approved":
        return False, prov, "license_not_approved"

    dec = decisions.get(img)
    if split in ("val", "test"):
        if sub_collection != "moon_manual":
            return False, prov, "non_manual_in_eval"
        if not _is_approved_decision_verified(img, dec, review_dir, extracted_root, no_change_cache):
            return False, prov, "eval_tile_unapproved"
        return True, prov, "eval_approved"

    if split == "train":
        if dec and dec.get("decision") in ("rejected", "unresolved", "correction_requested"):
            return False, prov, f"train_tile_{dec.get('decision')}"
        if sub_collection == "moon_manual":
            if prov not in ("published_manual", "independently_reviewed_manual"):
                return False, prov, f"invalid_manual_provenance:{prov}"
            return True, prov, "train_manual_provenance_verified"
        if sub_collection == "coldspots":
            if prov not in ("model_assisted", "unknown_or_unresolved"):
                return False, prov, f"invalid_coldspot_provenance:{prov}"
            return True, prov, "train_coldspot_provenance_verified"
        return False, prov, f"unsupported_sub_collection:{sub_collection}"

    return False, prov, f"unsupported_split:{split}"


def build_experiment_manifest(
    manifest_dir: Path,
    review_dir: Path,
    extracted_root: Path | None = None,
) -> dict[str, Any]:
    """Task 2: Build provenance-separated manifests for EXP-A, EXP-B, EXP-C."""
    tile_rows = s1b._read_csv(manifest_dir / "tile_audit.csv")
    cls_map = {r["source_id"]: r for r in s1b._read_csv(manifest_dir / "source_classification.csv")}
    v2_groups = s1b._read_csv(manifest_dir / "geographic_groups_v2.csv")
    rev_rows = {r["source_id"]: r for r in s1b._read_csv(manifest_dir / "source_review.csv")}
    quarantined = {
        r["image"] for r in s1b._read_csv(manifest_dir / "quarantine_manifest.csv")
        if r["action"].startswith("quarantine")
    }
    decisions = load_review_decisions(review_dir)
    no_change_cache = _load_no_change_records(review_dir)
    if extracted_root is None:
        cand = manifest_dir.parent.parent / "extracted" / "bouldering2024"
        extracted_root = cand if cand.is_dir() else (manifest_dir.parent.parent / "extracted")

    sid_to_group_split: dict[str, tuple[str, str]] = {}
    for g in v2_groups:
        for sid in [s.strip() for s in g["source_ids"].split(";")]:
            sid_to_group_split[sid] = (g["region_group"], g["proposed_split"])

    prov_counts = Counter()
    by_split_prov: dict[str, Counter] = {s: Counter() for s in s1.SPLITS}
    exp_a_tiles = Counter()
    exp_b_tiles = Counter()
    eval_approved = Counter()
    train_manual_eligible = 0
    train_coldspot_eligible = 0

    for row in tile_rows:
        sid = row["source_id"]
        cls = cls_map.get(sid)
        if not cls or cls["body"] != "moon":
            continue
        sub = cls["sub_collection"]
        _, split = sid_to_group_split[sid]
        eligible, prov, _ = is_tile_eligible_for_export(
            row, sub, split, rev_rows, quarantined, decisions,
            review_dir, extracted_root=extracted_root, no_change_cache=no_change_cache,
        )
        prov_counts[prov] += 1
        by_split_prov[split][prov] += 1
        if prov == "quarantined":
            continue
        if sub == "moon_manual" and split == "train":
            exp_a_tiles["train"] += 1
            exp_b_tiles["train"] += 1
            if eligible:
                train_manual_eligible += 1
        elif sub == "coldspots" and split == "train":
            exp_b_tiles["train"] += 1
            if eligible:
                train_coldspot_eligible += 1
        elif split in ("val", "test"):
            exp_a_tiles[split] += 1
            exp_b_tiles[split] += 1
            if eligible and prov == "independently_reviewed_manual":
                eval_approved[split] += 1

    coldspot_qa = _coldspot_sample_qa_status(review_dir, extracted_root, no_change_cache)
    shared_eval_ready = (
        eval_approved["val"] > 0
        and eval_approved["val"] == exp_a_tiles["val"]
        and eval_approved["test"] > 0
        and eval_approved["test"] == exp_a_tiles["test"]
    )
    exp_a_ready = shared_eval_ready and train_manual_eligible == exp_a_tiles["train"] and exp_a_tiles["train"] > 0
    exp_b_ready = (
        exp_a_ready
        and train_coldspot_eligible == (exp_b_tiles["train"] - exp_a_tiles["train"])
        and train_coldspot_eligible > 0
        and coldspot_qa["passed"]
    )

    manifest = {
        "provenance_categories": list(PROVENANCE_CATEGORIES),
        "provenance_note": (
            "Cold-spot sources (Zenodo 14250970 coldspots/) contain a mix of manual and DL-predicted polygons; "
            "source-level provenance is recorded as model_assisted without fabricating instance-level provenance."
        ),
        "training_approval_policy": {
            "evaluation_val_test": "strict_tile_level_human_approval",
            "exp_a_manual_train": "verified_published_manual_provenance_and_approved_license",
            "exp_b_c_coldspot_train": "verified_model_assisted_provenance_and_full_94_tile_sample_qa",
        },
        "coldspot_sample_qa": coldspot_qa,
        "train_manual_eligible_tiles": train_manual_eligible,
        "train_coldspot_eligible_tiles": train_coldspot_eligible,
        "lunar_tile_provenance_counts": dict(prov_counts),
        "by_split_provenance_counts": {s: dict(by_split_prov[s]) for s in s1.SPLITS},
        "shared_evaluation": {
            "val_groups": [g["region_group"] for g in v2_groups if g["proposed_split"] == "val"],
            "test_groups": [g["region_group"] for g in v2_groups if g["proposed_split"] == "test"],
            "val_clean_tiles": exp_a_tiles["val"],
            "test_clean_tiles": exp_a_tiles["test"],
            "val_independently_reviewed_tiles": eval_approved["val"],
            "test_independently_reviewed_tiles": eval_approved["test"],
            "approved_for_evaluation": shared_eval_ready,
        },
        "experiments": {
            "EXP-A": {
                "name": "lunar_manual_v1",
                "description": "Manual-only training imagery (7 disjoint manual groups) evaluated on shared val/test.",
                "train_groups": [
                    g["region_group"] for g in v2_groups
                    if g["proposed_split"] == "train" and g["provenance_tier"] == "author_manual_unreviewed"
                ],
                "candidate_tile_counts": dict(exp_a_tiles),
                "approved_for_training": exp_a_ready,
            },
            "EXP-B": {
                "name": "lunar_mixed_v1",
                "description": "Manual training imagery plus approved mixed-provenance cold-spot imagery on shared val/test.",
                "train_groups": [g["region_group"] for g in v2_groups if g["proposed_split"] == "train"],
                "candidate_tile_counts": dict(exp_b_tiles),
                "approved_for_training": exp_b_ready,
            },
            "EXP-C": {
                "name": "lunar_finetune_v1",
                "description": "Two-stage curriculum: Stage 1 pretrain on approved mixed-provenance (EXP-B); Stage 2 fine-tune on manual-only (EXP-A); shared val/test.",
                "stage1_source": "EXP-B",
                "stage2_source": "EXP-A",
                "approved_for_training": exp_b_ready,
            },
        },
    }
    s1b._write_json(manifest_dir / "experiment_dataset_manifest.json", manifest)
    return manifest


def build_review_queues(
    extracted_root: Path,
    manifest_dir: Path,
    review_dir: Path,
    seed: int = 42,
) -> dict[str, Any]:
    """Tasks 3, 4, 5: Build prioritized evaluation queue and stratified cold-spot review queues."""
    review_dir.mkdir(parents=True, exist_ok=True)
    tile_rows = s1b._read_csv(manifest_dir / "tile_audit.csv")
    cls_map = {r["source_id"]: r for r in s1b._read_csv(manifest_dir / "source_classification.csv")}
    lunar_meta_map = {r["source_id"]: r for r in s1b._read_csv(manifest_dir / "lunar_source_metadata.csv")}
    v2_groups = s1b._read_csv(manifest_dir / "geographic_groups_v2.csv")
    quarantined = {
        r["image"] for r in s1b._read_csv(manifest_dir / "quarantine_manifest.csv")
        if r["action"].startswith("quarantine")
    }
    decisions = load_review_decisions(review_dir)

    sid_to_group_split: dict[str, tuple[str, str]] = {}
    for g in v2_groups:
        for sid in [s.strip() for s in g["source_ids"].split(";")]:
            sid_to_group_split[sid] = (g["region_group"], g["proposed_split"])

    def compute_tile_features(row: dict[str, str]) -> dict[str, Any]:
        sid = row["source_id"]
        gsd = float(lunar_meta_map[sid]["projected_tile_gsd_m_per_px"])
        w, h = int(row["width"]), int(row["height"])
        inst = int(row["instances"])
        area_m2 = (w * gsd) * (h * gsd)
        dens = inst / (area_m2 / 100.0) if area_m2 > 0 else 0.0

        bpx: list[float] = []
        for line in (extracted_root / row["label"]).read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            xy = [float(v) for v in line.split()[1:]]
            xs, ys = xy[::2], xy[1::2]
            bpx.append(max((max(xs) - min(xs)) * w, (max(ys) - min(ys)) * h))
        bpx_sorted = sorted(bpx)
        min_px = round(bpx_sorted[0], 2) if bpx_sorted else 0.0
        med_px = round(bpx_sorted[len(bpx_sorted) // 2], 2) if bpx_sorted else 0.0

        with Image.open(extracted_root / row["image"]) as im:
            arr = np.asarray(im.convert("L"), dtype=np.float32)
        mean_dn = round(float(arr.mean()), 2)
        std_dn = round(float(arr.std()), 2)
        dark_frac = round(float(np.mean(arr < 40.0)), 4)

        reasons = []
        score = 0.0
        if inst == 0:
            reasons.append("empty_label_completeness")
            score += 100.0
        if 0 < min_px <= 5.0:
            reasons.append("small_boulders_le_5px")
            score += 30.0
        if inst >= 80:
            reasons.append("dense_boulder_field")
            score += 25.0
        if std_dn < 22.0:
            reasons.append("low_contrast")
            score += 20.0
        if dark_frac >= 0.15 or mean_dn < 60.0 or mean_dn > 190.0:
            reasons.append("difficult_illumination")
            score += 15.0
        if not reasons:
            reasons.append("standard_sample")

        rg, sp = sid_to_group_split[sid]
        prov = tile_provenance_category(row, cls_map[sid]["sub_collection"], quarantined, decisions)
        return {
            "image": row["image"],
            "label": row["label"],
            "source_id": sid,
            "region_group": rg,
            "proposed_split": sp,
            "sub_collection": cls_map[sid]["sub_collection"],
            "provenance_category": prov,
            "gsd_m_per_px": gsd,
            "instances": inst,
            "min_bbox_px": min_px,
            "median_bbox_px": med_px,
            "density_per_100m2": round(dens, 4),
            "img_mean_dn": mean_dn,
            "img_std_dn": std_dn,
            "dark_shadow_frac": dark_frac,
            "priority_score": round(score + min(20.0, inst / 10.0), 2),
            "priority_reasons": "; ".join(reasons),
            "raw_mapped_evidence": (
                f"raw_mapped_polys={lunar_meta_map[sid]['mapped_tile_polygons']}; "
                f"area_km2={lunar_meta_map[sid]['mapped_area_km2']}"
            ),
        }

    eval_items: list[dict[str, Any]] = []
    coldspot_empty: list[dict[str, Any]] = []
    coldspot_by_src: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for row in tile_rows:
        sid = row["source_id"]
        cls = cls_map.get(sid)
        if not cls or cls["body"] != "moon" or row["image"] in quarantined:
            continue
        _, sp = sid_to_group_split[sid]
        if sp in ("val", "test"):
            eval_items.append(compute_tile_features(row))
        elif cls["sub_collection"] == "coldspots":
            if int(row["instances"]) == 0:
                coldspot_empty.append(compute_tile_features(row))
            else:
                coldspot_by_src[sid].append(row)

    # Stratified evaluation core subset (~10 per crater, up to 60 tiles) across all val/test groups
    eval_items.sort(key=lambda x: (-x["priority_score"], x["image"]))
    eval_by_grp: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in eval_items:
        eval_by_grp[item["region_group"]].append(item)

    core_images: set[str] = set()
    for grp, items in sorted(eval_by_grp.items()):
        # Pick top priority + stratified quantiles across density/contrast
        take = min(10, len(items))
        chosen = items[: max(1, take // 2)]
        rem = [x for x in items if x["image"] not in {c["image"] for c in chosen}]
        rem_sorted = sorted(rem, key=lambda x: (x["density_per_100m2"], x["img_std_dn"]))
        need = take - len(chosen)
        if need > 0 and rem_sorted:
            step = max(1, len(rem_sorted) // need)
            for k in range(0, len(rem_sorted), step):
                if len(chosen) >= take:
                    break
                chosen.append(rem_sorted[k])
        for c in chosen:
            core_images.add(c["image"])

    # Stratified cold-spot quality queue: 10 empty + 2 per cold-spot source (sparse/small vs dense/low-contrast)
    rng = random.Random(seed)
    coldspot_strat: list[dict[str, Any]] = []
    for sid in sorted(coldspot_by_src):
        cand_rows = coldspot_by_src[sid]
        cand_rows.sort(key=lambda r: (int(r["instances"]), r["image"]))
        picks = [cand_rows[0]]
        if len(cand_rows) > 1:
            picks.append(cand_rows[-1])
        for pr in picks:
            coldspot_strat.append(compute_tile_features(pr))

    # Assemble unified review_queue.csv
    queue_rows: list[dict[str, Any]] = []
    for idx, item in enumerate(eval_items, 1):
        queue_rows.append({
            "queue_id": f"EVAL-{idx:04d}",
            "queue_type": "evaluation_val_test",
            "eval_core_subset": str(item["image"] in core_images),
            "priority_rank": idx,
            **item,
        })
    for idx, item in enumerate(sorted(coldspot_empty, key=lambda x: x["image"]), 1):
        queue_rows.append({
            "queue_id": f"CSEMPTY-{idx:04d}",
            "queue_type": "coldspot_empty_10",
            "eval_core_subset": "False",
            "priority_rank": idx,
            **item,
        })
    coldspot_strat.sort(key=lambda x: (-x["priority_score"], x["image"]))
    for idx, item in enumerate(coldspot_strat, 1):
        queue_rows.append({
            "queue_id": f"CSSTRAT-{idx:04d}",
            "queue_type": "coldspot_stratified",
            "eval_core_subset": "False",
            "priority_rank": idx,
            **item,
        })

    s1.write_csv(review_dir / "review_queue.csv", REVIEW_QUEUE_FIELDS, queue_rows)

    # Initialize review_decisions.csv, annotation_corrections.json, review_progress.json ONLY if absent
    dec_path = review_dir / "review_decisions.csv"
    if not dec_path.is_file():
        s1.write_csv(dec_path, REVIEW_DECISION_FIELDS, [])
    corr_path = review_dir / "annotation_corrections.json"
    if not corr_path.is_file():
        s1b._write_json(corr_path, [])

    progress = compute_review_progress(review_dir)
    s1b._write_json(review_dir / "review_progress.json", progress)
    return {
        "total_queue_rows": len(queue_rows),
        "evaluation_val_test": len(eval_items),
        "evaluation_core_subset": len(core_images),
        "coldspot_empty_10": len(coldspot_empty),
        "coldspot_stratified": len(coldspot_strat),
        "progress": progress,
    }


APPROVED_DECISIONS = ("approved", "approved_no_change", "corrected_and_approved")


def compute_review_progress(review_dir: Path, extracted_root: Path | None = None) -> dict[str, Any]:
    """Compute real review progress from review_queue.csv and review_decisions.csv."""
    queue_rows = s1b._read_csv(review_dir / "review_queue.csv") if (review_dir / "review_queue.csv").is_file() else []
    decisions = load_review_decisions(review_dir)
    no_change_cache = _load_no_change_records(review_dir)
    by_type: dict[str, dict[str, int]] = defaultdict(
        lambda: {
            "total": 0,
            "reviewed": 0,
            "approved": 0,
            "rejected": 0,
            "correction_requested": 0,
            "unresolved": 0,
            "pending": 0,
        }
    )
    for q in queue_rows:
        qt = q["queue_type"]
        by_type[qt]["total"] += 1
        d = decisions.get(q["image"])
        dec_val = d.get("decision") if d else None
        if d and dec_val in APPROVED_DECISIONS and _is_approved_decision_verified(
            q["image"], d, review_dir, extracted_root, no_change_cache
        ):
            by_type[qt]["reviewed"] += 1
            by_type[qt]["approved"] += 1
        elif d and dec_val in ("rejected", "correction_requested", "unresolved") and d.get("reviewer_id"):
            by_type[qt]["reviewed"] += 1
            by_type[qt][dec_val] += 1
        else:
            by_type[qt]["pending"] += 1

    total = len(queue_rows)
    reviewed = sum(v["reviewed"] for v in by_type.values())
    return {
        "total_queued": total,
        "reviewed": reviewed,
        "pending": total - reviewed,
        "approved": sum(v["approved"] for v in by_type.values()),
        "rejected": sum(v["rejected"] for v in by_type.values()),
        "correction_requested": sum(v["correction_requested"] for v in by_type.values()),
        "unresolved": sum(v["unresolved"] for v in by_type.values()),
        "by_queue_type": dict(by_type),
    }


def export_approved_experiments(
    extracted_root: Path = EXTRACTED_DIR,
    manifest_dir: Path = MANIFEST_DIR,
    review_dir: Path = REVIEW_DIR,
    prepared_base: Path = PREPARED_BASE,
) -> dict[str, Any]:
    """Task 8: Export approved YOLO datasets via strict review-gated checks."""
    exp_manifest = s1b._read_json(manifest_dir / "experiment_dataset_manifest.json")
    tile_rows = s1b._read_csv(manifest_dir / "tile_audit.csv")
    cls_map = {r["source_id"]: r for r in s1b._read_csv(manifest_dir / "source_classification.csv")}
    v2_groups = s1b._read_csv(manifest_dir / "geographic_groups_v2.csv")
    rev_rows = {r["source_id"]: r for r in s1b._read_csv(manifest_dir / "source_review.csv")}
    quarantined = {
        r["image"] for r in s1b._read_csv(manifest_dir / "quarantine_manifest.csv")
        if r["action"].startswith("quarantine")
    }
    decisions = load_review_decisions(review_dir)
    no_change_cache = _load_no_change_records(review_dir)

    sid_to_group_split: dict[str, tuple[str, str]] = {}
    for g in v2_groups:
        for sid in [s.strip() for s in g["source_ids"].split(";")]:
            sid_to_group_split[sid] = (g["region_group"], g["proposed_split"])

    results: dict[str, Any] = {"exported": [], "blocked": {}}

    # Shared evaluation check
    eval_ready = exp_manifest["shared_evaluation"]["approved_for_evaluation"]
    if not eval_ready:
        results["blocked"]["shared_evaluation_v1"] = (
            f"Shared val/test independent review incomplete: "
            f"val {exp_manifest['shared_evaluation']['val_independently_reviewed_tiles']}/{exp_manifest['shared_evaluation']['val_clean_tiles']}, "
            f"test {exp_manifest['shared_evaluation']['test_independently_reviewed_tiles']}/{exp_manifest['shared_evaluation']['test_clean_tiles']}."
        )

    def _export_subset(target_name: str, include_train_subs: tuple[str, ...], include_train: bool = True) -> None:
        target = prepared_base / target_name
        selected: list[tuple[dict[str, str], str, str, str]] = []  # row, split, group, prov
        seen_hashes: dict[str, str] = {}
        group_splits: dict[str, str] = {}

        for row in tile_rows:
            sid = row["source_id"]
            cls = cls_map.get(sid)
            if not cls or cls["body"] != "moon" or row["image"] in quarantined:
                continue
            sub = cls["sub_collection"]
            rg, split = sid_to_group_split[sid]
            if split == "train":
                if not include_train or sub not in include_train_subs:
                    continue
            eligible, prov, reason = is_tile_eligible_for_export(
                row, sub, split, rev_rows, quarantined, decisions,
                review_dir, extracted_root=extracted_root, no_change_cache=no_change_cache,
            )
            if not eligible:
                raise ValueError(f"Unapproved tile blocked from {target_name}: {row['image']} ({reason})")
            if group_splits.setdefault(rg, split) != split:
                raise ValueError(f"Region leakage detected: {rg}")
            h = row["image_sha256"]
            if h in seen_hashes:
                raise ValueError(f"Duplicate image bytes blocked: {row['image']}")
            seen_hashes[h] = split
            for k, hk in (("image", "image_sha256"), ("label", "label_sha256")):
                p = (extracted_root / row[k]).resolve()
                if not p.is_relative_to(extracted_root.resolve()) or s1.digest(p) != row[hk]:
                    raise ValueError(f"Input integrity mismatch since audit: {p}")
            _, lbl_errors = s1.labels((extracted_root / row["label"]).resolve())
            if lbl_errors:
                raise ValueError(f"Invalid YOLO label geometry/format in {row['label']}: {lbl_errors[:3]}")
            selected.append((row, split, rg, prov))

        if not selected:
            raise ValueError(f"No approved tiles selected for {target_name}")
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)
        try:
            corrs_path = review_dir / "annotation_corrections.json"
            corr_raw = json.loads(corrs_path.read_text(encoding="utf-8")) if corrs_path.is_file() else []
            latest_corr_by_img: dict[str, dict[str, Any]] = {}
            for c in corr_raw:
                if c.get("record_type") == "polygon_correction" and c.get("image"):
                    latest_corr_by_img[c["image"]] = c

            manifest_rows = []
            counts = Counter()
            grp_sets = defaultdict(set)
            prov_sets = Counter()
            approvals = []
            for i, (row, split, rg, prov) in enumerate(selected):
                img = extracted_root / row["image"]
                lbl = extracted_root / row["label"]
                dec = decisions.get(row["image"])
                latest_corr = latest_corr_by_img.get(row["image"])
                label_source = "original_extracted"
                export_lbl_sha = row["label_sha256"]
                corr_rev = ""
                corr_author = ""
                if latest_corr is not None:
                    corr_author = str(latest_corr.get("reviewer_id", "")).strip()
                    dec_rev = dec["reviewer_id"].strip() if dec else ""
                    if not dec_rev or (corr_author and dec_rev.lower() == corr_author.lower()):
                        raise ValueError(
                            f"Self-approved or unreviewed correction blocked from {target_name}: {row['image']} "
                            f"(author={corr_author}, reviewer={dec_rev})"
                        )
                    overlay_path = (review_dir / latest_corr["overlay_file"]).resolve()
                    if not overlay_path.is_file():
                        raise ValueError(f"Missing approved correction overlay: {overlay_path}")
                    _, ov_errors = s1.labels(overlay_path)
                    if ov_errors:
                        raise ValueError(f"Invalid correction overlay label {overlay_path}: {ov_errors[:3]}")
                    lbl = overlay_path
                    export_lbl_sha = s1.digest(lbl)
                    if latest_corr.get("polygons_sha256") and export_lbl_sha != latest_corr["polygons_sha256"]:
                        raise ValueError(f"Correction overlay SHA-256 mismatch: {overlay_path}")
                    label_source = f"corrected_overlay_v{latest_corr['tile_version']}"
                    corr_rev = str(latest_corr.get("revision", ""))

                name = f"{i:06d}_{img.stem}"
                ip = target / split / "images" / (name + img.suffix.lower())
                lp = target / split / "labels" / (name + ".txt")
                ip.parent.mkdir(parents=True, exist_ok=True)
                lp.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(img, ip)
                shutil.copy2(lbl, lp)
                counts[split] += 1
                grp_sets[split].add(rg)
                prov_sets[prov] += 1
                approvals.append({
                    "image": row["image"],
                    "reviewer_id": dec["reviewer_id"] if dec else "source_provenance_verified",
                    "reviewed_utc": dec["reviewed_utc"] if dec else "",
                    "decision": dec["decision"] if dec else f"provenance:{prov}",
                    "label_source": label_source,
                    "correction_author": corr_author or None,
                    "correction_revision": corr_rev or None,
                })
                manifest_rows.append({
                    **row,
                    "region_group": rg,
                    "split": split,
                    "provenance": prov,
                    "gsd_m_per_px": rev_rows[row["source_id"]]["gsd_m_per_px"],
                    "export_image": ip.relative_to(target).as_posix(),
                    "label_source": label_source,
                    "export_label_sha256": export_lbl_sha,
                    "correction_revision": corr_rev,
                })

            yaml_dict = {"path": target.resolve().as_posix(), "names": {0: "boulder"}}
            for sp in ("train", "val", "test"):
                if counts[sp] > 0:
                    yaml_dict[sp] = f"{sp}/images"
            s1b._write_json(target / "data.yaml", yaml_dict)
            s1.write_csv(target / "manifest.csv", list(manifest_rows[0]), manifest_rows)
            s1b._write_json(target / "split_report.json", {
                "tile_counts": dict(counts),
                "group_counts": {k: len(v) for k, v in grp_sets.items()},
                "groups_by_split": {k: sorted(v) for k, v in grp_sets.items()},
                "provenance_counts": dict(prov_sets),
            })
            s1b._write_json(target / "provenance.json", dict(prov_sets))
            s1b._write_json(target / "approval_records.json", approvals)
            results["exported"].append(target_name)
        except Exception:
            shutil.rmtree(target, ignore_errors=True)
            raise

    # Try exporting shared_evaluation_v1 and each experiment strictly if approved
    for name, flag, inc_train, subs in [
        ("shared_evaluation_v1", eval_ready, False, ()),
        ("lunar_manual_v1", exp_manifest["experiments"]["EXP-A"]["approved_for_training"], True, ("moon_manual",)),
        ("lunar_mixed_v1", exp_manifest["experiments"]["EXP-B"]["approved_for_training"], True, ("moon_manual", "coldspots")),
        ("lunar_finetune_v1", exp_manifest["experiments"]["EXP-C"]["approved_for_training"], True, ("moon_manual", "coldspots")),
    ]:
        if not flag:
            if name not in results["blocked"]:
                results["blocked"][name] = "Human review approval incomplete; export gate enforced."
            continue
        _export_subset(name, subs, include_train=inc_train)

    return results


def evaluate_g0_readiness_v2(
    manifest_dir: Path = MANIFEST_DIR,
    meta_dir: Path = META_DIR,
    review_dir: Path = REVIEW_DIR,
    prepared_base: Path = PREPARED_BASE,
    apollo17_dir: Path = APOLLO17_DIR,
    tests_passed: bool | None = None,
) -> dict[str, Any]:
    """Task 10: Update g0_readiness_report.json with all 10 Stage 01C checks."""
    p_stats = s1b._read_json(manifest_dir / "planetary_statistics.json")
    q_rep = s1b._read_json(manifest_dir / "annotation_quality_report.json")
    v2_rep = s1b._read_json(manifest_dir / "split_validation_report_v2.json")
    exp_man = s1b._read_json(manifest_dir / "experiment_dataset_manifest.json")
    sources = s1b._read_json(meta_dir / "sources.json")
    progress = compute_review_progress(review_dir)

    apollo_val_path = apollo17_dir / "validation_report.json"
    apollo_ready = False
    if apollo_val_path.is_file():
        aval = s1b._read_json(apollo_val_path)
        apollo_ready = bool(aval.get("valid") and aval.get("native_resolutions_preserved") and aval.get("disjoint_from_bouldering2024"))

    exports_ok = all(
        (prepared_base / d / "data.yaml").is_file()
        for d in ("lunar_manual_v1", "shared_evaluation_v1")
    )

    checks = {
        "1_lunar_source_verification": p_stats.get("unresolved_source_count", 1) == 0,
        "2_dataset_license_verification": bool(sources.get("primary", {}).get("license_verified")),
        "3_geographic_split_independence": bool(v2_rep.get("leakage_free")) and v2_rep.get("coldspots_in_eval_splits", 1) == 0,
        "4_manual_training_representation": v2_rep.get("manual_only_split_group_counts", {}).get("train", 0) >= 7,
        "5_independent_evaluation_annotation_review": bool(exp_man["shared_evaluation"]["approved_for_evaluation"]),
        "6_documented_mixed_provenance_training_quality": progress.get("by_queue_type", {}).get("coldspot_empty_10", {}).get("reviewed", 0) == 10 and progress.get("by_queue_type", {}).get("coldspot_empty_10", {}).get("total", 0) == 10,
        "7_resolution_of_invalid_or_quarantined_inputs": q_rep.get("lunar_images_quarantined", 0) >= 1 and q_rep.get("extracted_dataset_modified") is False,
        "8_successful_approved_dataset_export": exports_ok,
        "9_apollo17_imagery_and_dem_readiness": apollo_ready,
        "10_automated_tests_passing": bool(tests_passed) if tests_passed is not None else False,
    }

    blockers: list[str] = []
    if not checks["5_independent_evaluation_annotation_review"]:
        blockers.append(
            f"Independent human evaluation review pending: "
            f"val {exp_man['shared_evaluation']['val_independently_reviewed_tiles']}/{exp_man['shared_evaluation']['val_clean_tiles']}, "
            f"test {exp_man['shared_evaluation']['test_independently_reviewed_tiles']}/{exp_man['shared_evaluation']['test_clean_tiles']}."
        )
    if not checks["6_documented_mixed_provenance_training_quality"]:
        cs_e = progress.get("by_queue_type", {}).get("coldspot_empty_10", {})
        blockers.append(
            f"Human cold-spot quality review pending: {cs_e.get('reviewed', 0)}/{cs_e.get('total', 10)} empty cold-spot tiles reviewed."
        )
    if not checks["8_successful_approved_dataset_export"]:
        blockers.append("Approved YOLO exports (scientific_data/prepared/lunar_manual_v1, shared_evaluation_v1, etc.) blocked until review sign-off.")
    if not checks["9_apollo17_imagery_and_dem_readiness"]:
        blockers.append("Apollo 17 504x504 m orthomosaic/DEM sample not yet acquired and validated.")
    if not checks["10_automated_tests_passing"]:
        blockers.append("Automated test suite run status not yet recorded as passing.")

    g0_passed = all(checks.values())
    report = {
        "stage": "01C",
        "g0_passed": g0_passed,
        "gate": "G0_PASSED" if g0_passed else "REVIEW_REQUIRED",
        "checks": checks,
        "unresolved_blockers": blockers,
    }
    s1b._write_json(manifest_dir / "g0_readiness_report.json", report)
    return report


def run_stage01c(
    extracted_root: Path = EXTRACTED_DIR,
    manifest_dir: Path = MANIFEST_DIR,
    meta_dir: Path = META_DIR,
    review_dir: Path = REVIEW_DIR,
    prepared_base: Path = PREPARED_BASE,
    apollo17_dir: Path = APOLLO17_DIR,
    seed: int = 42,
    tests_passed: bool | None = None,
) -> dict[str, Any]:
    """Execute full Stage 01C pipeline."""
    v2_rows, v2_report, comparison = optimize_geographic_split_v2(extracted_root, manifest_dir, meta_dir, seed=seed)
    exp_manifest = build_experiment_manifest(manifest_dir, review_dir, extracted_root=extracted_root)
    queue_summary = build_review_queues(extracted_root, manifest_dir, review_dir, seed=seed)
    export_res = export_approved_experiments(extracted_root, manifest_dir, review_dir, prepared_base)
    g0_report = evaluate_g0_readiness_v2(
        manifest_dir, meta_dir, review_dir, prepared_base, apollo17_dir, tests_passed=tests_passed
    )
    return {
        "split_validation_report_v2": v2_report,
        "split_comparison": comparison,
        "experiment_dataset_manifest": exp_manifest,
        "queue_summary": queue_summary,
        "export_results": export_res,
        "g0_readiness_report": g0_report,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--tests-passed", action="store_true")
    args = p.parse_args()
    res = run_stage01c(seed=args.seed, tests_passed=True if args.tests_passed else None)
    print(json.dumps({
        "split_v2_manual": res["split_validation_report_v2"]["manual_only_split_tile_counts"],
        "split_v2_groups": res["split_validation_report_v2"]["manual_only_split_group_counts"],
        "queue_summary": res["queue_summary"],
        "export_results": res["export_results"],
        "g0_readiness_report": res["g0_readiness_report"],
    }, indent=2))


if __name__ == "__main__":
    main()
