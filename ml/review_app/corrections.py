"""Controlled versioned polygon correction & second-reviewer approval workflow.

Preserves original extracted images and labels unchanged.
Never automatically approves corrections or allows self-approval by the correction author.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shapely.geometry import Polygon

from ml.datasets import stage01 as s1
from ml.datasets import stage01b as s1b
from ml.datasets import stage01c as s1c


def utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_correction_polygons(
    polygons: list[dict[str, Any]],
    image_width: int = 500,
    image_height: int = 500,
) -> dict[str, Any]:
    """Validate normalized YOLO-seg polygons (class 0 = boulder, finite [0,1], non-zero area, no duplicates)."""
    if not isinstance(polygons, list):
        raise ValueError("polygons must be a list.")

    seen_hashes: set[str] = set()
    yolo_lines: list[str] = []
    cleaned: list[dict[str, Any]] = []

    for idx, poly_obj in enumerate(polygons, start=1):
        cls_id = int(poly_obj.get("class_id", 0))
        if cls_id != 0:
            raise ValueError(f"Polygon {idx}: invalid class_id={cls_id} (only class 0 'boulder' is allowed).")
        pts_raw = poly_obj.get("points", [])
        if not isinstance(pts_raw, list) or len(pts_raw) < 3:
            raise ValueError(f"Polygon {idx}: must have at least 3 coordinate pairs.")

        pts: list[tuple[float, float]] = []
        for p in pts_raw:
            if not isinstance(p, (list, tuple)) or len(p) != 2:
                raise ValueError(f"Polygon {idx}: invalid coordinate pair {p}.")
            x, y = float(p[0]), float(p[1])
            if not (math.isfinite(x) and math.isfinite(y)):
                raise ValueError(f"Polygon {idx}: non-finite coordinate.")
            if x < 0.0 or x > 1.0 or y < 0.0 or y > 1.0:
                raise ValueError(f"Polygon {idx}: coordinate ({x}, {y}) outside [0, 1] image bounds.")
            pts.append((round(x, 6), round(y, 6)))

        geom = Polygon(pts)
        if not geom.is_valid or geom.area <= 0.0:
            raise ValueError(f"Polygon {idx}: invalid or zero-area polygon geometry.")

        canonical = json.dumps(pts)
        if canonical in seen_hashes:
            raise ValueError(f"Polygon {idx}: duplicate polygon detected.")
        seen_hashes.add(canonical)

        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        max_px = round(max((max(xs) - min(xs)) * image_width, (max(ys) - min(ys)) * image_height), 2)
        coords_flat = " ".join(f"{x:.6f} {y:.6f}" for x, y in pts)
        yolo_lines.append(f"0 {coords_flat}")
        cleaned.append({"class_id": 0, "points": [[x, y] for x, y in pts], "max_dim_px": max_px})

    yolo_text = ("\n".join(yolo_lines) + "\n") if yolo_lines else ""
    sha = hashlib.sha256(yolo_text.encode("utf-8")).hexdigest()
    return {
        "valid": True,
        "polygon_count": len(cleaned),
        "polygons": cleaned,
        "yolo_text": yolo_text,
        "polygons_sha256": sha,
    }


def load_corrections(review_dir: Path) -> list[dict[str, Any]]:
    path = review_dir / "annotation_corrections.json"
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def get_latest_polygon_correction(review_dir: Path, image: str) -> dict[str, Any] | None:
    """Return the latest polygon_correction entry for a given image, if any."""
    corrs = load_corrections(review_dir)
    matches = [c for c in corrs if c.get("image") == image and c.get("record_type") == "polygon_correction"]
    return matches[-1] if matches else None


def append_audit_event(review_dir: Path, event: dict[str, Any]) -> None:
    log_path = review_dir / "review_audit_log.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")


def load_original_polygons(extracted_root: Path, label_rel: str, width: int = 500, height: int = 500) -> list[dict[str, Any]]:
    lbl_path = (extracted_root / label_rel).resolve()
    if not lbl_path.is_relative_to(extracted_root.resolve()) or not lbl_path.is_file():
        return []
    polys = []
    for idx, line in enumerate(lbl_path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split()
        xy = [float(v) for v in parts[1:]]
        pts = [[xy[i], xy[i + 1]] for i in range(0, len(xy), 2)]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        max_px = max((max(xs) - min(xs)) * width, (max(ys) - min(ys)) * height)
        polys.append({"line": idx, "class_id": int(parts[0]), "points": pts, "max_dim_px": round(max_px, 2)})
    return polys


def save_polygon_correction(
    extracted_root: Path,
    review_dir: Path,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Save a versioned polygon correction without modifying original source files or auto-approving."""
    author_id = str(payload.get("reviewer_id", "")).strip()
    if not author_id:
        raise ValueError("reviewer_id (correction author) is required.")
    image = str(payload.get("image", "")).strip()
    if not image:
        raise ValueError("image path is required.")
    rationale = str(payload.get("rationale", "")).strip()
    if not rationale:
        raise ValueError("rationale is required for every polygon correction.")

    queue_rows = s1b._read_csv(review_dir / "review_queue.csv")
    q_match = next((r for r in queue_rows if r["image"] == image), None)
    if q_match is None:
        raise ValueError(f"Tile {image} is not in review_queue.csv.")

    val_res = validate_correction_polygons(payload.get("polygons", []))
    orig_polys = load_original_polygons(extracted_root, q_match["label"])
    orig_set = {json.dumps([[round(p[0], 6), round(p[1], 6)] for p in o["points"]]) for o in orig_polys}
    corr_set = {json.dumps(c["points"]) for c in val_res["polygons"]}
    added = len(corr_set - orig_set)
    removed = len(orig_set - corr_set)

    corrs = load_corrections(review_dir)
    tile_prev = [c for c in corrs if c.get("image") == image and c.get("record_type") == "polygon_correction"]
    tile_version = len(tile_prev) + 1
    now_utc = utc_now_str()

    # Write versioned YOLO-seg overlay file with exact UTF-8 LF bytes (never modifies extracted_root)
    rel_overlay = f"corrected_labels/{Path(image).stem}_v{tile_version}.txt"
    overlay_path = review_dir / rel_overlay
    if overlay_path.exists():
        raise ValueError(f"Immutable version file already exists: {rel_overlay}")
    overlay_path.parent.mkdir(parents=True, exist_ok=True)
    overlay_path.write_bytes(val_res["yolo_text"].encode("utf-8"))
    disk_sha = hashlib.sha256(overlay_path.read_bytes()).hexdigest()
    if disk_sha != val_res["polygons_sha256"]:
        raise ValueError(f"Disk SHA-256 verification failed after writing {rel_overlay}")

    entry = {
        "revision": len(corrs) + 1,
        "tile_version": tile_version,
        "record_type": "polygon_correction",
        "image": image,
        "tile_id": Path(image).name,
        "source_id": q_match["source_id"],
        "region_group": q_match["region_group"],
        "proposed_split": q_match["proposed_split"],
        "reviewer_id": author_id,
        "timestamp_utc": now_utc,
        "rationale": rationale,
        "original_polygon_count": len(orig_polys),
        "corrected_polygon_count": val_res["polygon_count"],
        "changed_polygons": {"added": added, "removed": removed},
        "polygons_sha256": val_res["polygons_sha256"],
        "overlay_file": rel_overlay,
        "polygons": val_res["polygons"],
        "review_status": "pending_independent_review",
    }
    corrs.append(entry)
    s1b._write_json(review_dir / "annotation_corrections.json", corrs)

    # Keep tile decision as correction_requested (never auto-approve!)
    s1c.append_review_decision(review_dir, {
        "image": image,
        "source_id": q_match["source_id"],
        "region_group": q_match["region_group"],
        "proposed_split": q_match["proposed_split"],
        "decision": "correction_requested",
        "incomplete_coverage": str(bool(payload.get("incomplete_coverage", False))),
        "suspected_missing_boulders": str(bool(payload.get("suspected_missing_boulders", False))),
        "questionable_annotations": str(bool(payload.get("questionable_annotations", False))),
        "reviewer_id": author_id,
        "reviewed_utc": now_utc,
        "comments": f"[v{tile_version} pending independent review] {rationale}",
    })
    progress = s1c.compute_review_progress(review_dir)
    s1b._write_json(review_dir / "review_progress.json", progress)

    append_audit_event(review_dir, {
        "event": "polygon_correction_submitted",
        "timestamp_utc": now_utc,
        "image": image,
        "tile_version": tile_version,
        "author_id": author_id,
        "proposed_split": q_match["proposed_split"],
        "changed_polygons": entry["changed_polygons"],
        "polygons_sha256": val_res["polygons_sha256"],
    })
    return {"correction": entry, "progress": progress}


def enforce_second_reviewer_rule(
    review_dir: Path,
    image: str,
    reviewer_id: str,
    expected_tile_version: int | None = None,
    expected_polygons_sha256: str | None = None,
) -> dict[str, Any] | None:
    """Block self-approval, stale version approval, and overlay hash mismatches."""
    latest_corr = get_latest_polygon_correction(review_dir, image)
    if latest_corr is not None:
        author = str(latest_corr.get("reviewer_id", "")).strip()
        if author and reviewer_id.strip().lower() == author.lower():
            raise ValueError(
                f"Independent review violation: correction author '{author}' cannot approve or "
                f"review their own correction (v{latest_corr['tile_version']}) for {Path(image).name}."
            )
        if expected_tile_version is not None and int(expected_tile_version) != int(latest_corr["tile_version"]):
            raise ValueError(
                f"Stale correction version rejected: expected v{expected_tile_version}, "
                f"but latest is v{latest_corr['tile_version']}."
            )
        if expected_polygons_sha256 is not None and expected_polygons_sha256 != latest_corr.get("polygons_sha256"):
            raise ValueError("Polygon SHA-256 mismatch against latest correction version.")
        overlay_path = review_dir / latest_corr["overlay_file"]
        if not overlay_path.is_file():
            raise ValueError(f"Missing correction overlay file: {latest_corr['overlay_file']}")
        actual_sha = hashlib.sha256(overlay_path.read_bytes()).hexdigest()
        if actual_sha != latest_corr.get("polygons_sha256"):
            raise ValueError(
                f"Overlay file SHA-256 mismatch on disk for v{latest_corr['tile_version']}: "
                f"disk={actual_sha} != recorded={latest_corr.get('polygons_sha256')}"
            )
    return latest_corr


def regenerate_lf_v2_from_v1(review_dir: Path, image: str) -> dict[str, Any]:
    """Safely regenerate an immutable LF-encoded v2 overlay from v1 when geometry is identical.

    Never modifies v1, never rewrites historical hashes, and never auto-approves v2.
    """
    corrs = load_corrections(review_dir)
    v1_matches = [
        c for c in corrs
        if c.get("image") == image and c.get("record_type") == "polygon_correction" and int(c.get("tile_version", 0)) == 1
    ]
    if not v1_matches:
        raise ValueError(f"No v1 polygon_correction found for {image}")
    v1 = v1_matches[-1]
    v1_path = review_dir / v1["overlay_file"]
    if not v1_path.is_file():
        raise ValueError(f"Missing v1 overlay file: {v1_path}")

    raw_v1 = v1_path.read_bytes()
    v1_disk_sha = hashlib.sha256(raw_v1).hexdigest()
    lf_bytes = raw_v1.replace(b"\r\n", b"\n")
    lf_sha = hashlib.sha256(lf_bytes).hexdigest()
    if lf_sha != v1["polygons_sha256"]:
        raise ValueError("v1 mismatch is NOT exclusively CRLF vs LF; cannot safely regenerate v2.")

    # Verify parsed v1 geometry matches recorded v1 polygons
    parsed_v1 = load_original_polygons(review_dir, v1["overlay_file"])
    if len(parsed_v1) != len(v1["polygons"]):
        raise ValueError("Parsed v1 polygon count does not match recorded v1.")
    for p_disk, p_rec in zip(parsed_v1, v1["polygons"]):
        pts_disk = [[round(pt[0], 6), round(pt[1], 6)] for pt in p_disk["points"]]
        pts_rec = [[round(pt[0], 6), round(pt[1], 6)] for pt in p_rec["points"]]
        if pts_disk != pts_rec:
            raise ValueError("Parsed v1 polygon geometry differs from recorded v1.")

    v2_matches = [
        c for c in corrs
        if c.get("image") == image and c.get("record_type") == "polygon_correction" and int(c.get("tile_version", 0)) == 2
    ]
    if v2_matches:
        raise ValueError(f"v2 already exists for {image}; immutable versions cannot be overwritten.")

    rel_v2 = f"corrected_labels/{Path(image).stem}_v2.txt"
    v2_path = review_dir / rel_v2
    if v2_path.exists():
        raise ValueError(f"Immutable v2 file already exists: {rel_v2}")
    v2_path.write_bytes(lf_bytes)
    v2_disk_sha = hashlib.sha256(v2_path.read_bytes()).hexdigest()
    if v2_disk_sha != lf_sha:
        raise ValueError("v2 disk SHA-256 verification failed.")

    now_utc = utc_now_str()
    v2_entry = {
        "revision": len(corrs) + 1,
        "tile_version": 2,
        "parent_version": 1,
        "record_type": "polygon_correction",
        "image": image,
        "tile_id": Path(image).name,
        "source_id": v1["source_id"],
        "region_group": v1["region_group"],
        "proposed_split": v1["proposed_split"],
        "reviewer_id": v1["reviewer_id"],
        "timestamp_utc": now_utc,
        "rationale": "CRLF-to-LF serialization normalization of v1; polygon geometry verified identical.",
        "original_polygon_count": v1["original_polygon_count"],
        "corrected_polygon_count": v1["corrected_polygon_count"],
        "changed_polygons": v1["changed_polygons"],
        "v1_disk_sha256": v1_disk_sha,
        "polygons_sha256": v2_disk_sha,
        "overlay_file": rel_v2,
        "polygons": v1["polygons"],
        "review_status": "pending_independent_review",
    }
    corrs.append(v2_entry)
    s1b._write_json(review_dir / "annotation_corrections.json", corrs)

    # Reset latest decision to correction_requested so v2 requires independent human approval
    s1c.append_review_decision(review_dir, {
        "image": image,
        "source_id": v1["source_id"],
        "region_group": v1["region_group"],
        "proposed_split": v1["proposed_split"],
        "decision": "correction_requested",
        "incomplete_coverage": "False",
        "suspected_missing_boulders": "True",
        "questionable_annotations": "False",
        "reviewer_id": v1["reviewer_id"],
        "reviewed_utc": now_utc,
        "comments": "[v2 LF-normalized from v1; pending independent 2nd-reviewer approval]",
    })
    progress = s1c.compute_review_progress(review_dir)
    s1b._write_json(review_dir / "review_progress.json", progress)

    append_audit_event(review_dir, {
        "event": "polygon_correction_regenerated_v2",
        "timestamp_utc": now_utc,
        "image": image,
        "parent_version": 1,
        "new_version": 2,
        "v1_disk_sha256": v1_disk_sha,
        "v2_disk_sha256": v2_disk_sha,
        "geometry_identical": True,
        "reason": "CRLF-to-LF serialization normalization",
    })
    return {"v2": v2_entry, "v1_disk_sha256": v1_disk_sha, "v2_disk_sha256": v2_disk_sha}


def record_no_change_adjudication(
    extracted_root: Path,
    review_dir: Path,
    payload: dict[str, Any],
    auth_mode: str = "authenticated_session",
) -> dict[str, Any]:
    """Record a defensible no_change_adjudication event without auto-approving."""
    reviewer_id = str(payload.get("reviewer_id", "")).strip()
    if not reviewer_id:
        raise ValueError("reviewer_id is required.")
    image = str(payload.get("image", "")).strip()
    rationale = str(payload.get("rationale", "")).strip()
    if not image or not rationale:
        raise ValueError("image and rationale are required for no_change_adjudication.")

    queue_rows = s1b._read_csv(review_dir / "review_queue.csv")
    q_match = next((r for r in queue_rows if r["image"] == image), None)
    if q_match is None:
        raise ValueError(f"Tile {image} is not in review_queue.csv.")

    img_sha = s1.digest((extracted_root / q_match["image"]).resolve())
    lbl_sha = s1.digest((extracted_root / q_match["label"]).resolve())
    now_utc = utc_now_str()
    corrs = load_corrections(review_dir)
    entry = {
        "revision": len(corrs) + 1,
        "record_type": "no_change_adjudication",
        "image": image,
        "tile_id": Path(image).name,
        "source_id": q_match["source_id"],
        "region_group": q_match["region_group"],
        "proposed_split": q_match["proposed_split"],
        "original_image_sha256": img_sha,
        "original_label_sha256": lbl_sha,
        "reviewer_id": reviewer_id,
        "auth_mode": auth_mode,
        "timestamp_utc": now_utc,
        "rationale": rationale,
        "quality_flags": {
            "incomplete_coverage": bool(payload.get("incomplete_coverage", False)),
            "suspected_missing_boulders": bool(payload.get("suspected_missing_boulders", False)),
            "questionable_annotations": bool(payload.get("questionable_annotations", False)),
        },
        "review_status": "pending_independent_confirmation",
    }
    corrs.append(entry)
    s1b._write_json(review_dir / "annotation_corrections.json", corrs)
    append_audit_event(review_dir, {
        "event": "no_change_adjudication",
        "timestamp_utc": now_utc,
        "image": image,
        "reviewer_id": reviewer_id,
        "auth_mode": auth_mode,
        "original_label_sha256": lbl_sha,
    })
    return entry


def confirm_no_change_adjudication(
    extracted_root: Path,
    review_dir: Path,
    payload: dict[str, Any],
    auth_mode: str = "authenticated_session",
) -> dict[str, Any]:
    """Independently confirm a pending no_change_adjudication without modifying source files."""
    if auth_mode != "authenticated_session":
        raise ValueError("Authenticated reviewer session is required to confirm no-change adjudication.")
    confirmer_id = str(payload.get("reviewer_id", "")).strip()
    if not confirmer_id:
        raise ValueError("Authenticated confirmer reviewer_id is required.")
    image = str(payload.get("image", "")).strip()
    if not image:
        raise ValueError("image path is required.")

    corrs = load_corrections(review_dir)
    adjs = [c for c in corrs if c.get("image") == image and c.get("record_type") == "no_change_adjudication"]
    if not adjs:
        raise ValueError(f"No pending no_change_adjudication found for {image}.")
    latest_adj = adjs[-1]
    adj_rev = int(latest_adj["revision"])

    expected_rev = payload.get("expected_adjudication_revision")
    if expected_rev is not None and int(expected_rev) != adj_rev:
        raise ValueError(f"Stale no_change_adjudication revision: expected {expected_rev}, latest is {adj_rev}.")

    existing_confs = [
        c for c in corrs
        if c.get("image") == image
        and c.get("record_type") == "no_change_confirmation"
        and int(c.get("adjudication_revision", -1)) == adj_rev
    ]
    if existing_confs:
        raise ValueError(f"Duplicate confirmation rejected: adjudication revision {adj_rev} already confirmed.")

    author_id = str(latest_adj.get("reviewer_id", "")).strip()
    if confirmer_id.lower() == author_id.lower():
        raise ValueError(
            f"Independent confirmation violation: author '{author_id}' cannot confirm their own no_change_adjudication."
        )

    queue_rows = s1b._read_csv(review_dir / "review_queue.csv")
    q_match = next((r for r in queue_rows if r["image"] == image), None)
    if q_match is None:
        raise ValueError(f"Tile {image} is not in review_queue.csv.")

    actual_img_sha = s1.digest((extracted_root / q_match["image"]).resolve())
    actual_lbl_sha = s1.digest((extracted_root / q_match["label"]).resolve())
    if actual_img_sha != latest_adj.get("original_image_sha256"):
        raise ValueError(f"Original image SHA-256 mismatch for {image}.")
    if actual_lbl_sha != latest_adj.get("original_label_sha256"):
        raise ValueError(f"Original label SHA-256 mismatch for {image}.")

    now_utc = utc_now_str()
    outcome = str(payload.get("outcome", "approved_no_change")).strip()
    if outcome not in ("approved_no_change", "rejected", "unresolved", "correction_requested"):
        raise ValueError(f"Invalid confirmation outcome: {outcome}")

    conf_entry = {
        "revision": len(corrs) + 1,
        "record_type": "no_change_confirmation",
        "adjudication_revision": adj_rev,
        "image": image,
        "tile_id": Path(image).name,
        "source_id": q_match["source_id"],
        "region_group": q_match["region_group"],
        "proposed_split": q_match["proposed_split"],
        "adjudication_author": author_id,
        "reviewer_id": confirmer_id,
        "auth_mode": auth_mode,
        "timestamp_utc": now_utc,
        "outcome": outcome,
        "original_image_sha256": actual_img_sha,
        "original_label_sha256": actual_lbl_sha,
        "comments": str(payload.get("comments", "")).strip(),
    }
    corrs.append(conf_entry)
    s1b._write_json(review_dir / "annotation_corrections.json", corrs)
    append_audit_event(review_dir, {
        "event": "no_change_confirmed",
        "timestamp_utc": now_utc,
        "image": image,
        "adjudication_revision": adj_rev,
        "adjudication_author": author_id,
        "confirmer_id": confirmer_id,
        "auth_mode": auth_mode,
        "outcome": outcome,
        "original_image_sha256": actual_img_sha,
        "original_label_sha256": actual_lbl_sha,
    })
    return conf_entry


def has_valid_confirmed_no_change(extracted_root: Path, review_dir: Path, image: str) -> bool:
    """Return True iff image has a no_change_adjudication and independent authenticated confirmation with matching hashes."""
    corrs = load_corrections(review_dir)
    adjs = [c for c in corrs if c.get("image") == image and c.get("record_type") == "no_change_adjudication"]
    if not adjs:
        return False
    latest_adj = adjs[-1]
    adj_rev = int(latest_adj["revision"])
    confs = [
        c for c in corrs
        if c.get("image") == image
        and c.get("record_type") == "no_change_confirmation"
        and int(c.get("adjudication_revision", -1)) == adj_rev
        and c.get("outcome") == "approved_no_change"
        and c.get("auth_mode") == "authenticated_session"
    ]
    if not confs:
        return False
    conf = confs[-1]
    if str(conf.get("reviewer_id", "")).strip().lower() == str(latest_adj.get("reviewer_id", "")).strip().lower():
        return False
    lbl_rel = image.replace("/images/", "/labels/").rsplit(".", 1)[0] + ".txt"
    lbl_path = (extracted_root / lbl_rel).resolve()
    if not lbl_path.is_file():
        return False
    return s1.digest(lbl_path) == conf.get("original_label_sha256")
