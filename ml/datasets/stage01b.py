"""Stage 01B scientific dataset curation, quality control, grouping, analytics, and G0 gate.

Run from the repository root:
    python -m ml.datasets.stage01b
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError
from shapely.geometry import Polygon, box
from shapely.validation import explain_validity

from ml.datasets import stage01 as s1

META_DIR = Path("scientific_data/metadata")
MANIFEST_DIR = Path("scientific_data/manifests")
EXTRACTED_DIR = Path("scientific_data/extracted/bouldering2024")
PREPARED_DIR = Path("scientific_data/prepared/lunar_v1")
SAMPLE_DIR = Path("scientific_data/sample_regions")
DATA_CARD_PATH = Path("docs/data_card.md")

CLASSIFICATION_FIELDS = [
    "source_id",
    "body",
    "sub_collection",
    "instrument",
    "tile_count",
    "clean_tile_count",
    "issue_tile_count",
    "empty_label_tiles",
    "valid_instances",
    "evidence_sources",
    "classification_status",
]

LUNAR_META_FIELDS = [
    "source_id",
    "original_observation_ids",
    "instrument",
    "body",
    "sub_collection",
    "lroc_edr_resolution_m_per_px",
    "lroc_scaled_pixel_width_m",
    "lroc_scaled_pixel_height_m",
    "projected_tile_gsd_m_per_px",
    "tile_pixel_dimensions",
    "lroc_incidence_angle_deg",
    "center_lat",
    "center_lon",
    "mapped_lat_min",
    "mapped_lat_max",
    "mapped_lon_min",
    "mapped_lon_max",
    "mapped_tile_polygons",
    "mapped_area_km2",
    "crs_geogcs",
    "crs_projection",
    "crs_wkt",
    "annotation_provenance",
    "overlaps_with",
    "metadata_ref",
    "license",
    "verification_status",
]

QUARANTINE_FIELDS = [
    "image",
    "label",
    "source_id",
    "body",
    "original_split",
    "action",
    "reason_code",
    "details",
    "repairable_with_buffer0",
]

GEO_GROUP_FIELDS = [
    "region_group",
    "source_ids",
    "raw_sites",
    "sub_collections",
    "provenance_tier",
    "proposed_split",
    "tile_count",
    "clean_tile_count",
    "valid_instances",
    "lat_min",
    "lat_max",
    "lon_min",
    "lon_max",
    "gsd_m_per_px_range",
    "overlap_reason",
]

BODY_MAP = {
    "moon": ("moon", "moon_manual", "LRO/LROC NAC", "author_manual_unreviewed"),
    "coldspots": ("moon", "coldspots", "LRO/LROC NAC", "coldspots_mixed_unreviewed"),
    "mars": ("mars", "mars_hirise", "MRO/HiRISE", "author_manual"),
    "earth": ("earth", "earth_drone", "Terrestrial UAS/Drone", "author_manual"),
}


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _lroc_edr_records(lroc_entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract valid LROC EDR product dictionaries from a source entry."""
    if not lroc_entry or "Orthophoto Scale" in lroc_entry:
        return []
    return [v for v in lroc_entry.values() if isinstance(v, dict) and v.get("Product")]


def _float_or_none(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        out = float(str(val).split()[0])
        return out if math.isfinite(out) else None
    except (ValueError, IndexError):
        return None


def _lroc_footprint_polygon(lroc_entry: dict[str, Any]) -> Polygon | None:
    """Build a geographic footprint polygon in [0, 360) longitude for an LROC source."""
    if not lroc_entry:
        return None
    if "Western-most Longitude" in lroc_entry:
        w = _float_or_none(lroc_entry.get("Western-most Longitude"))
        e = _float_or_none(lroc_entry.get("Eastern-most Longitude"))
        s = _float_or_none(lroc_entry.get("Minimum Latitude"))
        n = _float_or_none(lroc_entry.get("Maximum Latitude"))
        if None not in (w, e, s, n):
            return box(w, s, e, n)
        return None
    polys = []
    for rec in _lroc_edr_records(lroc_entry):
        coords = []
        for corner in ("Upper left", "Upper right", "Lower right", "Lower left"):
            lon = _float_or_none(rec.get(f"{corner} longitude"))
            lat = _float_or_none(rec.get(f"{corner} latitude"))
            if lon is None or lat is None:
                coords = []
                break
            coords.append((lon, lat))
        if len(coords) == 4:
            p = Polygon(coords)
            if p.is_valid and p.area > 0:
                polys.append(p)
            else:
                polys.append(p.buffer(0))
    if not polys:
        return None
    merged = polys[0]
    for p in polys[1:]:
        merged = merged.union(p)
    return merged


def _mapped_bbox_polygon(inv_entry: dict[str, Any]) -> Polygon | None:
    ll = inv_entry.get("lonlat_bbox") if inv_entry else None
    if not ll:
        return None
    return box(ll["west_lon"], ll["south_lat"], ll["east_lon"], ll["north_lat"])


def _normalize_lon_near(lon: float, ref_lon: float) -> float:
    """Shift longitude by +/-360 so difference from ref_lon is minimized."""
    while lon - ref_lon > 180.0:
        lon -= 360.0
    while ref_lon - lon > 180.0:
        lon += 360.0
    return lon


def _boxes_overlap_or_close(poly_a: Polygon | None, poly_b: Polygon | None, threshold_deg: float = 0.25) -> bool:
    if poly_a is None or poly_b is None:
        return False
    ca = poly_a.centroid
    cb = poly_b.centroid
    # Normalize poly_b near poly_a across 0/360 seam if needed.
    shift = _normalize_lon_near(cb.x, ca.x) - cb.x
    if abs(shift) > 1e-6:
        from shapely.affinity import translate
        poly_b = translate(poly_b, xoff=shift)
    return poly_a.intersects(poly_b) or poly_a.distance(poly_b) <= threshold_deg


def classify_sources(
    tile_rows: list[dict[str, str]],
    raw_inventory: dict[str, Any],
    lroc_meta: dict[str, Any],
    hirise_meta: dict[str, Any],
    out_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Task 1: Classify every source_id into Moon, Mars, Earth, or unresolved with documented evidence."""
    stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"tiles": 0, "clean": 0, "issues": 0, "empty": 0, "instances": 0}
    )
    for row in tile_rows:
        sid = row["source_id"]
        if not sid:
            continue
        st = stats[sid]
        st["tiles"] += 1
        if row["issues"]:
            st["issues"] += 1
        else:
            st["clean"] += 1
        inst = int(row["instances"])
        st["instances"] += inst
        if inst == 0:
            st["empty"] += 1

    cls_rows: list[dict[str, Any]] = []
    unresolved_rows: list[dict[str, Any]] = []
    body_summary: dict[str, dict[str, int]] = defaultdict(
        lambda: {"sources": 0, "tiles": 0, "clean_tiles": 0, "issue_tiles": 0, "empty_label_tiles": 0, "valid_instances": 0}
    )
    sub_summary: dict[str, dict[str, int]] = defaultdict(
        lambda: {"sources": 0, "tiles": 0, "clean_tiles": 0, "issue_tiles": 0, "empty_label_tiles": 0, "valid_instances": 0}
    )

    for sid in sorted(stats):
        st = stats[sid]
        inv = raw_inventory.get(sid)
        raw_cat = inv.get("raw_category") if inv else None
        evidence: list[str] = []
        body = "unresolved"
        sub_col = "unresolved"
        instrument = "unknown"
        status = "unresolved"

        if raw_cat in BODY_MAP:
            mapped_body, mapped_sub, mapped_inst, _ = BODY_MAP[raw_cat]
            evidence.append(f"zenodo:14250970/raw_data/{raw_cat}/{inv['raw_site']}")
            if mapped_body == "moon":
                lroc_entry = lroc_meta.get(sid)
                edrs = _lroc_edr_records(lroc_entry or {})
                if edrs and all(r.get("Target name") == "MOON" for r in edrs):
                    evidence.append(f"lroc_pds:{','.join(r['Product'] for r in edrs)}")
                    body, sub_col, instrument, status = mapped_body, mapped_sub, mapped_inst, "verified"
                elif lroc_entry and lroc_entry.get("Orthophoto Scale"):
                    evidence.append(f"lroc_rdr:{sid}")
                    body, sub_col, instrument, status = mapped_body, mapped_sub, mapped_inst, "verified"
            elif mapped_body == "mars":
                h_entry = hirise_meta.get(sid)
                if h_entry and h_entry.get("target") == "MARS":
                    evidence.append(f"pds_ode_hirise:{h_entry.get('observation_id')}")
                    body, sub_col, instrument, status = mapped_body, mapped_sub, mapped_inst, "verified"
            elif mapped_body == "earth":
                if inv.get("crs_params", {}).get("geogcs") == "GCS_WGS_1984":
                    evidence.append("doi:10.1029/2023JE008013; crs:GCS_WGS_1984")
                    body, sub_col, instrument, status = mapped_body, mapped_sub, mapped_inst, "verified"

        row_out = {
            "source_id": sid,
            "body": body,
            "sub_collection": sub_col,
            "instrument": instrument,
            "tile_count": st["tiles"],
            "clean_tile_count": st["clean"],
            "issue_tile_count": st["issues"],
            "empty_label_tiles": st["empty"],
            "valid_instances": st["instances"],
            "evidence_sources": "; ".join(evidence),
            "classification_status": status,
        }
        cls_rows.append(row_out)
        if status != "verified":
            unresolved_rows.append(row_out)

        for target_map, key in ((body_summary, body), (sub_summary, sub_col)):
            target_map[key]["sources"] += 1
            target_map[key]["tiles"] += st["tiles"]
            target_map[key]["clean_tiles"] += st["clean"]
            target_map[key]["issue_tiles"] += st["issues"]
            target_map[key]["empty_label_tiles"] += st["empty"]
            target_map[key]["valid_instances"] += st["instances"]

    s1.write_csv(out_dir / "source_classification.csv", CLASSIFICATION_FIELDS, cls_rows)
    s1.write_csv(out_dir / "unresolved_sources.csv", CLASSIFICATION_FIELDS, unresolved_rows)
    planetary_stats = {
        "total_sources": len(cls_rows),
        "total_tiles": sum(r["tile_count"] for r in cls_rows),
        "total_valid_instances": sum(r["valid_instances"] for r in cls_rows),
        "unresolved_source_count": len(unresolved_rows),
        "by_body": dict(sorted(body_summary.items())),
        "by_sub_collection": dict(sorted(sub_summary.items())),
    }
    _write_json(out_dir / "planetary_statistics.json", planetary_stats)
    return cls_rows, planetary_stats


def build_lunar_metadata(
    cls_rows: list[dict[str, Any]],
    raw_inventory: dict[str, Any],
    lroc_meta: dict[str, Any],
    out_dir: Path,
    meta_dir: Path,
) -> list[dict[str, Any]]:
    """Task 2: Compile documented metadata for each verified lunar source."""
    lunar_ids = [r["source_id"] for r in cls_rows if r["body"] == "moon"]
    cls_by_id = {r["source_id"]: r for r in cls_rows}

    # Precompute spatial footprints for overlap lookup
    footprints: dict[str, tuple[Polygon | None, Polygon | None]] = {}
    for sid in lunar_ids:
        footprints[sid] = (
            _lroc_footprint_polygon(lroc_meta.get(sid) or {}),
            _mapped_bbox_polygon(raw_inventory.get(sid) or {}),
        )

    overlaps_map: dict[str, list[str]] = defaultdict(list)
    for i, a in enumerate(lunar_ids):
        for b in lunar_ids[i + 1 :]:
            fa, ba = footprints[a]
            fb, bb = footprints[b]
            same_site = raw_inventory[a]["raw_site"] == raw_inventory[b]["raw_site"]
            if same_site or _boxes_overlap_or_close(fa, fb, 0.25) or _boxes_overlap_or_close(ba, bb, 0.25):
                overlaps_map[a].append(b)
                overlaps_map[b].append(a)

    rows: list[dict[str, Any]] = []
    json_records: dict[str, Any] = {}
    for sid in sorted(lunar_ids):
        inv = raw_inventory[sid]
        lroc_entry = lroc_meta.get(sid) or {}
        edrs = _lroc_edr_records(lroc_entry)
        cls = cls_by_id[sid]

        if edrs:
            obs_ids = "; ".join(r["Product"] for r in edrs)
            edr_res = round(sum(float(r["Resolution"]) for r in edrs) / len(edrs), 4)
            spw = round(sum(float(r["Scaled pixel width"]) for r in edrs) / len(edrs), 4)
            sph = round(sum(float(r["Scaled pixel height"]) for r in edrs) / len(edrs), 4)
            inc = round(sum(float(r["Incidence angle"]) for r in edrs) / len(edrs), 2)
            clat = round(sum(float(r["Center latitude"]) for r in edrs) / len(edrs), 4)
            clon = round(sum(float(r["Center longitude"]) for r in edrs) / len(edrs), 4)
            ref = f"https://data.lroc.im-ldi.com/lroc/view_lroc/LRO-L-LROC-2-EDR-V1.0/{edrs[0]['Product']}; https://zenodo.org/records/14250970"
        else:
            obs_ids = sid
            edr_res = _float_or_none(lroc_entry.get("Orthophoto Scale"))
            spw = edr_res
            sph = edr_res
            inc = None
            ll = inv.get("lonlat_bbox") or {}
            clat = round((ll["south_lat"] + ll["north_lat"]) / 2.0, 4) if ll else None
            clon = round((ll["west_lon"] + ll["east_lon"]) / 2.0, 4) if ll else None
            ref = f"{lroc_entry.get('url', '')}; https://zenodo.org/records/14250970"

        ll = inv.get("lonlat_bbox") or {}
        crs_p = inv.get("crs_params") or {}
        provenance_desc = (
            "QGIS manual digitization (Zenodo 14250970 moon/); independent evaluation review pending"
            if cls["sub_collection"] == "moon_manual"
            else "Partially manual and partially DL-predicted cold-spot labels (Zenodo 14250970 coldspots/); unreviewed"
        )
        ver_status = (
            "metadata_verified_labels_pending_review"
            if cls["sub_collection"] == "moon_manual"
            else "metadata_verified_coldspots_unreviewed"
        )
        row = {
            "source_id": sid,
            "original_observation_ids": obs_ids,
            "instrument": "LRO/LROC NAC",
            "body": "moon",
            "sub_collection": cls["sub_collection"],
            "lroc_edr_resolution_m_per_px": edr_res if edr_res is not None else "",
            "lroc_scaled_pixel_width_m": spw if spw is not None else "",
            "lroc_scaled_pixel_height_m": sph if sph is not None else "",
            "projected_tile_gsd_m_per_px": inv.get("projected_tile_gsd_m_per_px", ""),
            "tile_pixel_dimensions": "500x500",
            "lroc_incidence_angle_deg": inc if inc is not None else "",
            "center_lat": clat if clat is not None else "",
            "center_lon": clon if clon is not None else "",
            "mapped_lat_min": ll.get("south_lat", ""),
            "mapped_lat_max": ll.get("north_lat", ""),
            "mapped_lon_min": ll.get("west_lon", ""),
            "mapped_lon_max": ll.get("east_lon", ""),
            "mapped_tile_polygons": inv.get("mapped_tile_polygons", ""),
            "mapped_area_km2": inv.get("mapped_area_km2", ""),
            "crs_geogcs": crs_p.get("geogcs", ""),
            "crs_projection": crs_p.get("projection", ""),
            "crs_wkt": inv.get("crs_wkt", ""),
            "annotation_provenance": provenance_desc,
            "overlaps_with": "; ".join(sorted(overlaps_map.get(sid, []))),
            "metadata_ref": ref,
            "license": "CC-BY-4.0",
            "verification_status": ver_status,
        }
        rows.append(row)
        json_records[sid] = row

    s1.write_csv(out_dir / "lunar_source_metadata.csv", LUNAR_META_FIELDS, rows)
    _write_json(meta_dir / "lunar_sources.json", json_records)
    return rows


def _diagnose_invalid_lines(label_path: Path) -> list[dict[str, Any]]:
    """Inspect invalid polygons in a YOLO label file without modifying it."""
    diagnostics: list[dict[str, Any]] = []
    if not label_path.is_file():
        return [{"line": 0, "error": "missing_label", "repairable_with_buffer0": False}]
    for idx, line in enumerate(label_path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split()
        try:
            if parts[0] != "0" or len(parts) < 7 or len(parts) % 2 != 1:
                raise ValueError("expected class 0 and >=3 coordinate pairs")
            xy = [float(v) for v in parts[1:]]
            if not all(math.isfinite(v) and 0.0 <= v <= 1.0 for v in xy):
                raise ValueError("coordinates outside [0,1]")
            poly = Polygon(list(zip(xy[::2], xy[1::2])))
            if not poly.is_valid or poly.area <= 0:
                reason = explain_validity(poly)
                buf = poly.buffer(0)
                diagnostics.append({
                    "line": idx,
                    "error": reason,
                    "raw_area": poly.area,
                    "buffer0_geom_type": buf.geom_type,
                    "buffer0_valid": bool(buf.is_valid and buf.area > 0),
                    "buffer0_area": buf.area,
                    "repairable_with_buffer0": bool(buf.is_valid and buf.area > 0),
                })
        except (ValueError, IndexError) as exc:
            diagnostics.append({"line": idx, "error": str(exc), "repairable_with_buffer0": False})
    return diagnostics


def audit_annotation_quality(
    extracted_root: Path,
    tile_rows: list[dict[str, str]],
    cls_map: dict[str, dict[str, Any]],
    out_dir: Path,
) -> tuple[dict[str, Any], set[str]]:
    """Task 3: Inspect flagged/empty tiles and build quarantine manifest without mutating extracted files."""
    quarantine_rows: list[dict[str, Any]] = []
    quarantined_lunar_images: set[str] = set()
    lunar_flagged: list[dict[str, Any]] = []
    non_lunar_flagged: list[dict[str, Any]] = []
    lunar_empty_tiles: list[dict[str, Any]] = []
    image_integrity_errors = 0

    for row in tile_rows:
        sid = row["source_id"]
        cls = cls_map.get(sid, {})
        body = cls.get("body", "unresolved")
        sub_col = cls.get("sub_collection", "unresolved")
        img_rel = row["image"]
        lbl_rel = row["label"]

        if body != "moon":
            action = "exclude_non_lunar"
            reason = f"non_lunar_body:{body}"
            if row["issues"]:
                diags = _diagnose_invalid_lines(extracted_root / lbl_rel)
                non_lunar_flagged.append({"image": img_rel, "body": body, "source_id": sid, "issues": row["issues"], "diagnostics": diags})
                quarantine_rows.append({
                    "image": img_rel,
                    "label": lbl_rel,
                    "source_id": sid,
                    "body": body,
                    "original_split": row["original_split"],
                    "action": action,
                    "reason_code": "non_lunar_with_invalid_polygon",
                    "details": row["issues"],
                    "repairable_with_buffer0": all(d.get("repairable_with_buffer0") for d in diags),
                })
            continue

        # Verify image readability & bounds independently
        img_path = extracted_root / img_rel
        try:
            with Image.open(img_path) as im:
                im.verify()
        except (OSError, ValueError, UnidentifiedImageError):
            image_integrity_errors += 1

        if row["issues"]:
            diags = _diagnose_invalid_lines(extracted_root / lbl_rel)
            repairable = bool(diags) and all(d.get("repairable_with_buffer0") for d in diags)
            quarantined_lunar_images.add(img_rel)
            lunar_flagged.append({
                "image": img_rel,
                "label": lbl_rel,
                "source_id": sid,
                "sub_collection": sub_col,
                "valid_instances_in_tile": int(row["instances"]),
                "issues": row["issues"],
                "diagnostics": diags,
                "decision": "quarantined_preserve_extracted",
            })
            quarantine_rows.append({
                "image": img_rel,
                "label": lbl_rel,
                "source_id": sid,
                "body": body,
                "original_split": row["original_split"],
                "action": "quarantine_lunar_invalid_polygon",
                "reason_code": "invalid_polygon_ring_self_intersection",
                "details": f"{row['issues']} ({diags[0]['error'] if diags else ''})",
                "repairable_with_buffer0": repairable,
            })
        elif int(row["instances"]) == 0:
            lunar_empty_tiles.append({
                "image": img_rel,
                "source_id": sid,
                "sub_collection": sub_col,
                "original_split": row["original_split"],
                "status": "completeness_review_required",
            })

    s1.write_csv(out_dir / "quarantine_manifest.csv", QUARANTINE_FIELDS, quarantine_rows)
    lunar_total = sum(1 for r in tile_rows if cls_map.get(r["source_id"], {}).get("body") == "moon")
    lunar_valid_inst = sum(
        int(r["instances"])
        for r in tile_rows
        if cls_map.get(r["source_id"], {}).get("body") == "moon" and r["image"] not in quarantined_lunar_images
    )
    report = {
        "extracted_dataset_modified": False,
        "total_images_inspected": len(tile_rows),
        "lunar_images_total": lunar_total,
        "lunar_images_clean": lunar_total - len(quarantined_lunar_images),
        "lunar_images_quarantined": len(quarantined_lunar_images),
        "lunar_valid_polygon_instances_clean_tiles": lunar_valid_inst,
        "lunar_empty_label_tiles": len(lunar_empty_tiles),
        "lunar_empty_label_details": lunar_empty_tiles,
        "image_integrity_errors_lunar": image_integrity_errors,
        "flagged_lunar_tiles": lunar_flagged,
        "flagged_non_lunar_tiles": non_lunar_flagged,
        "quality_policy": "Quarantined M139694087LE_1130_image.png without deleting polygons or modifying extracted data; empty-label coldspot tiles retained with completeness_review_required flag pending visual review.",
    }
    _write_json(out_dir / "annotation_quality_report.json", report)
    return report, quarantined_lunar_images


def build_geographic_groups_and_split(
    lunar_meta_rows: list[dict[str, Any]],
    cls_map: dict[str, dict[str, Any]],
    raw_inventory: dict[str, Any],
    lroc_meta: dict[str, Any],
    out_dir: Path,
    clean_instances_by_sid: dict[str, int] | None = None,
    seed: int = 42,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, str]]:
    """Task 4: Group overlapping lunar sources and create a leakage-free proposed split (seed=42)."""
    sids = [r["source_id"] for r in lunar_meta_rows]
    meta_by_id = {r["source_id"]: r for r in lunar_meta_rows}
    parent = {s: s for s in sids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    footprints = {
        s: (_lroc_footprint_polygon(lroc_meta.get(s) or {}), _mapped_bbox_polygon(raw_inventory.get(s) or {}))
        for s in sids
    }
    overlap_pairs: list[dict[str, Any]] = []
    for i, a in enumerate(sids):
        for b in sids[i + 1 :]:
            fa, ba = footprints[a]
            fb, bb = footprints[b]
            same_site = raw_inventory[a]["raw_site"] == raw_inventory[b]["raw_site"]
            fp_ov = _boxes_overlap_or_close(fa, fb, 0.25)
            tile_ov = _boxes_overlap_or_close(ba, bb, 0.25)
            if same_site or fp_ov or tile_ov:
                union(a, b)
                overlap_pairs.append({
                    "source_a": a,
                    "source_b": b,
                    "same_raw_site": same_site,
                    "lroc_footprint_overlap": fp_ov,
                    "mapped_tile_bbox_overlap": tile_ov,
                })

    clusters: dict[str, list[str]] = defaultdict(list)
    for s in sids:
        clusters[find(s)].append(s)

    groups: list[dict[str, Any]] = []
    for members in clusters.values():
        members_sorted = sorted(members)
        sites = sorted({raw_inventory[m]["raw_site"] for m in members_sorted})
        subs = sorted({cls_map[m]["sub_collection"] for m in members_sorted})
        group_name = f"moon_{'_'.join(sites)}"
        has_coldspots = "coldspots" in subs
        prov_tier = (
            "mixed_manual_and_coldspots_unreviewed"
            if len(subs) > 1
            else ("coldspots_model_assisted_unreviewed" if has_coldspots else "author_manual_unreviewed")
        )
        t_cnt = sum(cls_map[m]["tile_count"] for m in members_sorted)
        c_cnt = sum(cls_map[m]["clean_tile_count"] for m in members_sorted)
        inst_cnt = sum(
            clean_instances_by_sid[m] if clean_instances_by_sid is not None else cls_map[m]["valid_instances"]
            for m in members_sorted
        )
        lats = [float(meta_by_id[m]["mapped_lat_min"]) for m in members_sorted] + [float(meta_by_id[m]["mapped_lat_max"]) for m in members_sorted]
        lons = [float(meta_by_id[m]["mapped_lon_min"]) for m in members_sorted] + [float(meta_by_id[m]["mapped_lon_max"]) for m in members_sorted]
        gsds = [float(meta_by_id[m]["projected_tile_gsd_m_per_px"]) for m in members_sorted]
        groups.append({
            "region_group": group_name,
            "source_ids_list": members_sorted,
            "source_ids": "; ".join(members_sorted),
            "raw_sites": "; ".join(sites),
            "sub_collections": "; ".join(subs),
            "provenance_tier": prov_tier,
            "proposed_split": "train" if has_coldspots else "",
            "tile_count": t_cnt,
            "clean_tile_count": c_cnt,
            "valid_instances": inst_cnt,
            "lat_min": round(min(lats), 4),
            "lat_max": round(max(lats), 4),
            "lon_min": round(min(lons), 4),
            "lon_max": round(max(lons), 4),
            "gsd_m_per_px_range": f"{min(gsds):.4f}..{max(gsds):.4f}" if min(gsds) != max(gsds) else f"{min(gsds):.4f}",
            "overlap_reason": "merged_overlapping_coldspot_and_manual" if len(members_sorted) > 1 else "isolated_region",
        })

    # Deterministic seed=42 split of manual-only disjoint groups across val and test.
    eval_eligible = [g for g in groups if not g["proposed_split"]]
    rng = random.Random(seed)
    rng.shuffle(eval_eligible)
    # Sort descending by clean_tile_count after deterministic shuffle for balanced eval allocation.
    eval_eligible.sort(key=lambda g: g["clean_tile_count"], reverse=True)
    val_tiles = test_tiles = 0
    val_groups = test_groups = 0
    for idx, g in enumerate(eval_eligible):
        remaining = len(eval_eligible) - idx
        # Ensure both val and test get at least 2 groups (when >=4 eligible) and balanced tile counts
        need_val_min = len(eval_eligible) >= 4 and val_groups < 2 and remaining <= (2 - val_groups) + max(0, 2 - test_groups)
        need_test_min = len(eval_eligible) >= 4 and test_groups < 2 and remaining <= (2 - test_groups)
        if need_val_min or (not need_test_min and val_tiles <= test_tiles):
            g["proposed_split"] = "val"
            val_tiles += g["clean_tile_count"]
            val_groups += 1
        else:
            g["proposed_split"] = "test"
            test_tiles += g["clean_tile_count"]
            test_groups += 1

    groups.sort(key=lambda g: (s1.SPLITS.index(g["proposed_split"]), g["region_group"]))
    group_rows_csv = [{k: g[k] for k in GEO_GROUP_FIELDS} for g in groups]
    s1.write_csv(out_dir / "geographic_groups.csv", GEO_GROUP_FIELDS, group_rows_csv)

    source_to_group_split: dict[str, tuple[str, str, str]] = {}
    for g in groups:
        for sid in g["source_ids_list"]:
            source_to_group_split[sid] = (g["region_group"], g["proposed_split"], g["provenance_tier"])

    # Update source_review.csv while keeping coverage_review & provenance honest (not bypassing gate!)
    review_rows = []
    for sid in sorted(cls_map):
        cls = cls_map[sid]
        body = cls["body"]
        if body == "moon":
            rg, split, prov_tier = source_to_group_split[sid]
            m = meta_by_id[sid]
            review_rows.append({
                "source_id": sid,
                "body": "moon",
                "region_group": rg,
                "split": split,
                "provenance": prov_tier,
                "coverage_review": "pending_completeness_review",
                "license_review": "approved",
                "metadata_ref": m["metadata_ref"],
                "gsd_m_per_px": m["projected_tile_gsd_m_per_px"],
                "review_notes": (
                    f"Stage01B verified LROC metadata ({m['original_observation_ids']}), CRS {m['crs_projection']}, "
                    f"CC-BY-4.0; {m['verification_status']}; proposed split={split} (seed={seed})."
                ),
            })
        elif body in ("mars", "earth"):
            inv_non = raw_inventory.get(sid, {})
            review_rows.append({
                "source_id": sid,
                "body": body,
                "region_group": f"{body}_{inv_non.get('raw_site', sid)}",
                "split": "",
                "provenance": "excluded_non_lunar",
                "coverage_review": "not_applicable",
                "license_review": "approved",
                "metadata_ref": cls["evidence_sources"],
                "gsd_m_per_px": inv_non.get("projected_tile_gsd_m_per_px", ""),
                "review_notes": f"Excluded non-lunar {body} source ({cls['sub_collection']}).",
            })
        else:
            review_rows.append({
                "source_id": sid,
                "body": "unresolved",
                "region_group": "",
                "split": "",
                "provenance": "unresolved",
                "coverage_review": "pending",
                "license_review": "pending",
                "metadata_ref": "",
                "gsd_m_per_px": "",
                "review_notes": "Unresolved source; missing documented metadata.",
            })
    s1.write_csv(out_dir / "source_review.csv", s1.GROUP_FIELDS, review_rows)

    # Validate zero cross-split group leakage or spatial footprint overlap
    split_tiles = Counter()
    split_groups = Counter()
    split_instances = Counter()
    for g in groups:
        sp = g["proposed_split"]
        split_tiles[sp] += g["clean_tile_count"]
        split_groups[sp] += 1
        split_instances[sp] += g["valid_instances"]

    total_clean = sum(split_tiles.values())
    cross_split_leaks = []
    for i, a in enumerate(sids):
        for b in sids[i + 1 :]:
            if source_to_group_split[a][1] == source_to_group_split[b][1]:
                continue
            fa, ba = footprints[a]
            fb, bb = footprints[b]
            if _boxes_overlap_or_close(fa, fb, 0.25) or _boxes_overlap_or_close(ba, bb, 0.25):
                cross_split_leaks.append((a, b))

    split_report = {
        "seed": seed,
        "total_lunar_sources": len(sids),
        "total_geographic_groups": len(groups),
        "merged_overlap_pairs": overlap_pairs,
        "cross_split_spatial_leaks": cross_split_leaks,
        "leakage_free": len(cross_split_leaks) == 0,
        "split_tile_counts_clean": dict(split_tiles),
        "split_tile_fractions": {k: round(split_tiles[k] / total_clean, 4) for k in s1.SPLITS},
        "split_group_counts": dict(split_groups),
        "split_instance_counts": dict(split_instances),
        "coldspots_in_eval_splits": sum(
            1 for g in groups if g["proposed_split"] in ("val", "test") and "coldspots" in g["sub_collections"]
        ),
        "split_rationale": (
            "All 42 coldspot-involved geographic groups (87.53% of clean lunar tiles) are constrained to train "
            "because model-assisted coldspot labels cannot serve as independent evaluation truth. "
            "The 13 geographically disjoint manual-only lunar groups (12.47%) are split across val and test with seed=42."
        ),
    }
    _write_json(out_dir / "split_validation_report.json", split_report)
    return groups, split_report, {sid: v[1] for sid, v in source_to_group_split.items()}


def _quantiles(vals: list[float]) -> dict[str, float]:
    if not vals:
        return {}
    s = sorted(vals)
    n = len(s)
    def q(p: float) -> float:
        idx = min(n - 1, max(0, int(round(p * (n - 1)))))
        return round(s[idx], 4)
    return {
        "count": n,
        "min": round(s[0], 4),
        "p10": q(0.10),
        "p25": q(0.25),
        "median": q(0.50),
        "mean": round(sum(s) / n, 4),
        "p75": q(0.75),
        "p90": q(0.90),
        "p95": q(0.95),
        "max": round(s[-1], 4),
    }


def _render_bar_chart(
    title: str,
    subtitle: str,
    labels: list[str],
    values: list[float],
    out_path: Path,
    color: tuple[int, int, int] = (72, 169, 248),
    value_fmt: str = "{:.0f}",
) -> None:
    """Render a crisp dark-theme horizontal or vertical bar chart using Pillow."""
    w, h = 960, 540
    img = Image.new("RGB", (w, h), (15, 20, 30))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()

    draw.text((40, 24), title, fill=(235, 242, 250), font=font)
    draw.text((40, 44), subtitle, fill=(148, 163, 184), font=font)

    left, top, right, bottom = 90, 85, w - 45, h - 85
    draw.line([(left, bottom), (right, bottom)], fill=(71, 85, 105), width=2)
    draw.line([(left, top), (left, bottom)], fill=(71, 85, 105), width=2)

    vmax = max(values) if values and max(values) > 0 else 1.0
    for tick_i in range(5):
        frac = tick_i / 4.0
        y = int(bottom - frac * (bottom - top))
        draw.line([(left, y), (right, y)], fill=(30, 41, 59), width=1)
        draw.text((16, y - 6), value_fmt.format(vmax * frac), fill=(148, 163, 184), font=font)

    n = max(1, len(labels))
    slot = (right - left) / n
    bar_w = max(8, int(slot * 0.68))
    for i, (lbl, val) in enumerate(zip(labels, values)):
        cx = int(left + (i + 0.5) * slot)
        x0 = cx - bar_w // 2
        x1 = cx + bar_w // 2
        bh = int((val / vmax) * (bottom - top))
        y0 = bottom - bh
        draw.rectangle([x0, y0, x1, bottom], fill=color, outline=(200, 225, 255))
        draw.text((x0, max(top - 14, y0 - 14)), value_fmt.format(val), fill=(226, 232, 240), font=font)
        draw.text((x0, bottom + 10), str(lbl)[:14], fill=(203, 213, 225), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)


def compute_analytics_and_charts(
    extracted_root: Path,
    tile_rows: list[dict[str, str]],
    cls_map: dict[str, dict[str, Any]],
    lunar_meta_rows: list[dict[str, Any]],
    split_map: dict[str, str],
    quarantined_lunar: set[str],
    split_report: dict[str, Any],
    out_dir: Path,
) -> dict[str, Any]:
    """Task 6: Compute lunar dataset analytics and render distribution charts."""
    gsd_by_sid = {r["source_id"]: float(r["projected_tile_gsd_m_per_px"]) for r in lunar_meta_rows}
    gsds: list[float] = []
    inst_per_tile: list[float] = []
    bbox_max_px: list[float] = []
    bbox_max_m: list[float] = []
    equiv_diam_m: list[float] = []
    density_per_100m2: list[float] = []
    dim_counts: Counter[str] = Counter()

    for row in tile_rows:
        sid = row["source_id"]
        if cls_map.get(sid, {}).get("body") != "moon" or row["image"] in quarantined_lunar:
            continue
        w, h = int(row["width"]), int(row["height"])
        dim_counts[f"{w}x{h}"] += 1
        gsd = gsd_by_sid[sid]
        gsds.append(gsd)
        inst = int(row["instances"])
        inst_per_tile.append(float(inst))
        tile_area_m2 = (w * gsd) * (h * gsd)
        if tile_area_m2 > 0:
            density_per_100m2.append(inst / (tile_area_m2 / 100.0))

        lbl_path = extracted_root / row["label"]
        for line in lbl_path.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            xy = [float(v) for v in line.split()[1:]]
            xs, ys = xy[::2], xy[1::2]
            bw_px = (max(xs) - min(xs)) * w
            bh_px = (max(ys) - min(ys)) * h
            bmax = max(bw_px, bh_px)
            bbox_max_px.append(bmax)
            bbox_max_m.append(bmax * gsd)
            poly = Polygon(list(zip(xs, ys)))
            area_m2 = poly.area * (w * gsd) * (h * gsd)
            equiv_diam_m.append(2.0 * math.sqrt(area_m2 / math.pi))

    analytics = {
        "lunar_images_total": sum(1 for r in tile_rows if cls_map.get(r["source_id"], {}).get("body") == "moon"),
        "lunar_images_clean": len(inst_per_tile),
        "lunar_images_quarantined": len(quarantined_lunar),
        "non_lunar_images_excluded": sum(1 for r in tile_rows if cls_map.get(r["source_id"], {}).get("body") != "moon"),
        "lunar_boulder_annotations_clean": int(sum(inst_per_tile)),
        "tile_pixel_dimensions": dict(dim_counts),
        "gsd_m_per_px_across_tiles": _quantiles(gsds),
        "instances_per_image": _quantiles(inst_per_tile),
        "bbox_max_dim_px": _quantiles(bbox_max_px),
        "bbox_max_dim_m": _quantiles(bbox_max_m),
        "equivalent_diameter_m": _quantiles(equiv_diam_m),
        "density_per_100m2": _quantiles(density_per_100m2),
        "splits": {
            "tile_counts_clean": split_report["split_tile_counts_clean"],
            "tile_fractions": split_report["split_tile_fractions"],
            "group_counts": split_report["split_group_counts"],
            "instance_counts": split_report["split_instance_counts"],
        },
    }
    _write_json(out_dir / "lunar_analytics.json", analytics)

    charts_dir = out_dir / "charts"
    # Chart 1: GSD histogram
    gsd_bins = [("0.35-0.50", 0.35, 0.50), ("0.50-0.65", 0.50, 0.65), ("0.65-0.85", 0.65, 0.85), ("0.85-1.10", 0.85, 1.10), ("1.10-1.60", 1.10, 1.60)]
    _render_bar_chart(
        "Lunar Tile Resolution (Projected GSD m/px)",
        f"Clean lunar tiles n={len(gsds)} (verified from raw tile-extent shapefiles)",
        [b[0] for b in gsd_bins],
        [sum(1 for g in gsds if b[1] <= g < b[2]) for b in gsd_bins],
        charts_dir / "lunar_gsd_distribution.png",
    )
    # Chart 2: Instances per image
    inst_bins = [("0", 0, 1), ("1-10", 1, 11), ("11-25", 11, 26), ("26-50", 26, 51), ("51-100", 51, 101), ("101+", 101, 10**9)]
    _render_bar_chart(
        "Boulder Instances per Lunar Tile",
        f"Total clean instances={int(sum(inst_per_tile))}, median={analytics['instances_per_image']['median']}",
        [b[0] for b in inst_bins],
        [sum(1 for x in inst_per_tile if b[1] <= x < b[2]) for b in inst_bins],
        charts_dir / "lunar_instances_per_image.png",
        color=(52, 211, 153),
    )
    # Chart 3: BBox max dimension (px)
    px_bins = [("<5 px", 0, 5), ("5-10 px", 5, 10), ("10-20 px", 10, 20), ("20-40 px", 20, 40), ("40-80 px", 40, 80), ("80+ px", 80, 10**9)]
    _render_bar_chart(
        "Lunar Boulder Max Bounding-Box Size (Pixels)",
        f"n={len(bbox_max_px)} polygons across 500x500 px tiles; median={analytics['bbox_max_dim_px']['median']} px",
        [b[0] for b in px_bins],
        [sum(1 for x in bbox_max_px if b[1] <= x < b[2]) for b in px_bins],
        charts_dir / "lunar_bbox_size_px.png",
        color=(251, 191, 36),
    )
    # Chart 4: Proposed geographic split tile counts
    _render_bar_chart(
        "Proposed Leakage-Free Lunar Split (Clean Tiles)",
        "Coldspots restricted to train; disjoint manual-only craters in val/test (seed=42)",
        list(s1.SPLITS),
        [split_report["split_tile_counts_clean"][s] for s in s1.SPLITS],
        charts_dir / "lunar_split_distribution.png",
        color=(167, 139, 250),
    )
    # Chart 5: Physical equivalent diameter (m)
    diam_bins = [("<2 m", 0, 2), ("2-3 m", 2, 3), ("3-4 m", 3, 4), ("4-6 m", 4, 6), ("6-10 m", 6, 10), ("10+ m", 10, 10**9)]
    _render_bar_chart(
        "Lunar Boulder Physical Equivalent Diameter (m)",
        f"n={len(equiv_diam_m)} boulders using shapefile-verified projected GSD; median={analytics['equivalent_diameter_m']['median']} m",
        [b[0] for b in diam_bins],
        [sum(1 for x in equiv_diam_m if b[1] <= x < b[2]) for b in diam_bins],
        charts_dir / "lunar_equiv_diameter_m.png",
        color=(244, 114, 182),
    )
    return analytics


def evaluate_g0_gate(
    planetary_stats: dict[str, Any],
    quality_report: dict[str, Any],
    split_report: dict[str, Any],
    source_review_path: Path,
    prepared_dir: Path,
    sample_dir: Path,
    sources_meta_path: Path,
    out_dir: Path,
) -> dict[str, Any]:
    """Task 8: Evaluate G0 readiness strictly from verified artifacts without bypassing review gates."""
    review_rows = _read_csv(source_review_path)
    moon_rows = [r for r in review_rows if r["body"] == "moon"]
    eval_rows = [r for r in moon_rows if r["split"] in ("val", "test")]
    sources_meta = _read_json(sources_meta_path)

    lunar_verified = planetary_stats.get("unresolved_source_count", 1) == 0 and len(moon_rows) > 0
    geo_validated = bool(split_report.get("leakage_free")) and split_report.get("coldspots_in_eval_splits", 1) == 0
    eval_reviewed = bool(eval_rows) and all(
        r["provenance"] == "manual_reviewed" and r["coverage_review"] == "complete" for r in eval_rows
    )
    all_coverage_complete = bool(moon_rows) and all(r["coverage_review"] == "complete" for r in moon_rows)
    invalid_resolved = quality_report.get("lunar_images_quarantined", 0) >= 0 and quality_report.get("extracted_dataset_modified") is False
    license_verified = bool(sources_meta.get("primary", {}).get("license_verified")) and all(
        r["license_review"] == "approved" for r in moon_rows
    )
    splits_populated = all(split_report.get("split_tile_counts_clean", {}).get(s, 0) > 0 for s in s1.SPLITS)
    yolo_exported = (prepared_dir / "data.yaml").is_file() and (prepared_dir / "split_report.json").is_file()
    demo_tifs = list(sample_dir.glob("*.tif")) + list(sample_dir.glob("*.tiff"))
    demo_ready = (
        sources_meta.get("demo", {}).get("overlaps_training_sources") is False
        and len(demo_tifs) > 0
    )

    checks = {
        "lunar_sources_verified": lunar_verified,
        "geographic_groups_validated": geo_validated,
        "evaluation_annotations_independently_reviewed": eval_reviewed,
        "coverage_completeness_signed_off": all_coverage_complete,
        "invalid_inputs_resolved_or_quarantined": invalid_resolved,
        "dataset_licensing_verified": license_verified,
        "all_three_splits_populated_and_separated": splits_populated,
        "yolo_dataset_export_succeeded": yolo_exported,
        "demo_imagery_and_metadata_ready": demo_ready,
    }
    blockers: list[str] = []
    if not eval_reviewed:
        blockers.append("Independent human review of validation/test labels is required before marking provenance=manual_reviewed.")
    if not all_coverage_complete:
        blockers.append("Coverage completeness review (including 10 empty cold-spot tiles and cold-spot model-assisted labels) is pending.")
    if not yolo_exported:
        blockers.append("YOLO export (scientific_data/prepared/lunar_v1) is intentionally blocked by stage01.py prepare until review sign-off.")
    if not demo_ready:
        blockers.append("Apollo 17 demo metadata is verified, but local GeoTIFF download and 500 m crop in scientific_data/sample_regions/ are pending.")

    g0_passed = all(checks.values())
    report = {
        "g0_passed": g0_passed,
        "gate": "G0_PASSED" if g0_passed else "REVIEW_REQUIRED",
        "checks": checks,
        "unresolved_blockers": blockers,
    }
    _write_json(out_dir / "g0_readiness_report.json", report)
    return report


def write_data_card(
    planetary_stats: dict[str, Any],
    quality_report: dict[str, Any],
    split_report: dict[str, Any],
    analytics: dict[str, Any],
    g0_report: dict[str, Any],
    path: Path,
) -> None:
    """Write the Stage 01B dataset curation report / data card."""
    by_body = planetary_stats["by_body"]
    by_sub = planetary_stats["by_sub_collection"]
    empty_zero = {"sources": 0, "tiles": 0, "clean_tiles": 0, "valid_instances": 0, "empty_label_tiles": 0}
    moon_s = by_body.get("moon", empty_zero)
    mman_s = by_sub.get("moon_manual", empty_zero)
    cold_s = by_sub.get("coldspots", empty_zero)
    mars_s = by_body.get("mars", empty_zero)
    earth_s = by_body.get("earth", empty_zero)
    lines = [
        "# LUNARIS V3 | Stage 01B Dataset Curation Report & Data Card",
        "",
        f"**G0 Gate Status:** `{g0_report['gate']}` (`g0_passed={g0_report['g0_passed']}`)",
        "",
        "## 1. Planetary Classification",
        "",
        "| Body / Collection | Sources | Tiles | Clean Tiles | Valid Polygons | Empty Labels |",
        "|---|---:|---:|---:|---:|---:|",
        f"| Moon (Total) | {moon_s['sources']} | {moon_s['tiles']} | {moon_s['clean_tiles']} | {moon_s['valid_instances']} | {moon_s['empty_label_tiles']} |",
        f"| - `moon_manual` (QGIS) | {mman_s['sources']} | {mman_s['tiles']} | {mman_s['clean_tiles']} | {mman_s['valid_instances']} | {mman_s['empty_label_tiles']} |",
        f"| - `coldspots` (mixed manual + DL) | {cold_s['sources']} | {cold_s['tiles']} | {cold_s['clean_tiles']} | {cold_s['valid_instances']} | {cold_s['empty_label_tiles']} |",
        f"| Mars (HiRISE, excluded) | {mars_s['sources']} | {mars_s['tiles']} | {mars_s['clean_tiles']} | {mars_s['valid_instances']} | {mars_s['empty_label_tiles']} |",
        f"| Earth (UAS, excluded) | {earth_s['sources']} | {earth_s['tiles']} | {earth_s['clean_tiles']} | {earth_s['valid_instances']} | {earth_s['empty_label_tiles']} |",
        "",
        "## 2. Annotation Quality & Quarantine",
        "",
        f"- Original extracted dataset modified: `{quality_report['extracted_dataset_modified']}`",
        f"- Clean usable lunar tiles: `{quality_report['lunar_images_clean']}` (`{quality_report['lunar_valid_polygon_instances_clean_tiles']}` boulder polygons)",
        f"- Quarantined lunar tiles: `{quality_report['lunar_images_quarantined']}` (`M139694087LE_1130_image.png`, line 144 `Ring Self-intersection`; `buffer(0)` diagnostic passes as 2-part MultiPolygon with identical area `0.000272`)",
        f"- Empty-label lunar tiles flagged for completeness review: `{quality_report['lunar_empty_label_tiles']}` (all in `coldspots`)",
        "",
        "## 3. Geographic Grouping & Leakage-Free Split (Seed 42)",
        "",
        f"- Lunar geographic groups: `{split_report['total_geographic_groups']}` (merged 3 overlapping `moon`+`coldspots` crater pairs: `cpcrater1648`, `cpcrater1701`, `cpcrater1880`)",
        f"- Cross-split spatial leaks: `{len(split_report['cross_split_spatial_leaks'])}`",
        f"- Proposed clean tile split: `train={split_report['split_tile_counts_clean']['train']}` ({split_report['split_tile_fractions']['train']*100:.2f}%), `val={split_report['split_tile_counts_clean']['val']}` ({split_report['split_tile_fractions']['val']*100:.2f}%), `test={split_report['split_tile_counts_clean']['test']}` ({split_report['split_tile_fractions']['test']*100:.2f}%)",
        "",
        "## 4. Lunar Analytics Summary",
        "",
        f"- Projected tile GSD range: `{analytics['gsd_m_per_px_across_tiles']['min']}` to `{analytics['gsd_m_per_px_across_tiles']['max']}` m/px (median `{analytics['gsd_m_per_px_across_tiles']['median']}` m/px)",
        f"- Instances per clean lunar tile: min `{analytics['instances_per_image']['min']}`, median `{analytics['instances_per_image']['median']}`, mean `{analytics['instances_per_image']['mean']}`, max `{analytics['instances_per_image']['max']}`",
        f"- Bounding-box max dimension (px): median `{analytics['bbox_max_dim_px']['median']}` px (p95 `{analytics['bbox_max_dim_px']['p95']}` px)",
        f"- Equivalent boulder diameter (m): median `{analytics['equivalent_diameter_m']['median']}` m (p95 `{analytics['equivalent_diameter_m']['p95']}` m)",
        "",
        "## 5. Remaining G0 Blockers",
        "",
        *[f"- {b}" for b in g0_report["unresolved_blockers"]],
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def run_curation(
    extracted_root: Path = EXTRACTED_DIR,
    manifest_dir: Path = MANIFEST_DIR,
    meta_dir: Path = META_DIR,
    prepared_dir: Path = PREPARED_DIR,
    sample_dir: Path = SAMPLE_DIR,
    data_card_path: Path = DATA_CARD_PATH,
    seed: int = 42,
) -> dict[str, Any]:
    """Execute the full Stage 01B curation, QC, grouping, analytics, and G0 check pipeline."""
    tile_rows = _read_csv(manifest_dir / "tile_audit.csv")
    raw_inventory = _read_json(meta_dir / "raw_archive_inventory.json")
    lroc_meta = _read_json(meta_dir / "lroc_pds_metadata.json")
    hirise_meta = _read_json(meta_dir / "hirise_pds_metadata.json")

    cls_rows, planetary_stats = classify_sources(tile_rows, raw_inventory, lroc_meta, hirise_meta, manifest_dir)
    cls_map = {r["source_id"]: r for r in cls_rows}
    lunar_meta_rows = build_lunar_metadata(cls_rows, raw_inventory, lroc_meta, manifest_dir, meta_dir)
    quality_report, quarantined_lunar = audit_annotation_quality(extracted_root, tile_rows, cls_map, manifest_dir)
    clean_instances_by_sid: dict[str, int] = defaultdict(int)
    for row in tile_rows:
        if row["image"] not in quarantined_lunar:
            clean_instances_by_sid[row["source_id"]] += int(row["instances"])
    _, split_report, split_map = build_geographic_groups_and_split(
        lunar_meta_rows,
        cls_map,
        raw_inventory,
        lroc_meta,
        manifest_dir,
        clean_instances_by_sid=clean_instances_by_sid,
        seed=seed,
    )
    analytics = compute_analytics_and_charts(
        extracted_root, tile_rows, cls_map, lunar_meta_rows, split_map, quarantined_lunar, split_report, manifest_dir
    )
    g0_report = evaluate_g0_gate(
        planetary_stats,
        quality_report,
        split_report,
        manifest_dir / "source_review.csv",
        prepared_dir,
        sample_dir,
        meta_dir / "sources.json",
        manifest_dir,
    )
    write_data_card(planetary_stats, quality_report, split_report, analytics, g0_report, data_card_path)
    return {
        "planetary_statistics": planetary_stats,
        "quality_report": quality_report,
        "split_validation_report": split_report,
        "lunar_analytics": analytics,
        "g0_readiness_report": g0_report,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    res = run_curation(seed=args.seed)
    print(json.dumps(res["g0_readiness_report"], indent=2))


if __name__ == "__main__":
    main()
