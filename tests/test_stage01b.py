import csv
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image

from ml.datasets import stage01 as s1
from ml.datasets import stage01b as s1b


def _make_synthetic_workspace(root: Path):
    """Create minimal synthetic extracted dataset + metadata for Stage 01B tests."""
    extracted = root / "extracted"
    manifests = root / "manifests"
    meta = root / "metadata"
    prepared = root / "prepared"
    sample = root / "sample"
    for d in (manifests, meta, sample):
        d.mkdir(parents=True, exist_ok=True)

    # Create 4 sources:
    # 1) M100000001 (moon_manual, craterA) - overlaps M100000002!
    # 2) M100000002 (coldspots, craterA)
    # 3) M100000003 (moon_manual, craterB, disjoint)
    # 4) M100000004 (moon_manual, craterC, disjoint)
    # 5) M100000005 (moon_manual, craterD, disjoint)
    # 6) M100000006 (moon_manual, craterE, disjoint)
    # 7) ESP_999999_1000_RED (mars)
    # 8) unresolved_src (no metadata evidence)
    sources = [
        ("M100000001", "train", "0 0.1 0.1 0.5 0.1 0.5 0.5\n", 10),
        ("M100000002", "train", "0 0.1 0.1 0.5 0.1 0.5 0.5\n", 20),
        ("M100000003", "train", "0 0.1 0.1 0.5 0.1 0.5 0.5\n", 30),
        ("M100000004", "validation", "0 0.1 0.1 0.5 0.1 0.5 0.5\n", 40),
        ("M100000005", "test", "0 0.1 0.1 0.5 0.1 0.5 0.5\n", 50),
        ("M100000006", "test", "0 0.1 0.1 0.5 0.1 0.5 0.5\n", 60),
        ("ESP_999999_1000_RED", "train", "0 0.1 0.1 0.5 0.1 0.5 0.5\n", 70),
        ("unresolved_src", "train", "0 0.1 0.1 0.5 0.1 0.5 0.5\n", 80),
    ]
    for sid, split, lbl_txt, shade in sources:
        (extracted / split / "images").mkdir(parents=True, exist_ok=True)
        (extracted / split / "labels").mkdir(parents=True, exist_ok=True)
        stem = f"{sid}_00001_image"
        Image.new("L", (64, 64), shade).save(extracted / split / "images" / f"{stem}.png")
        (extracted / split / "labels" / f"{stem}.txt").write_text(lbl_txt, encoding="utf-8")

    # Add one self-intersecting polygon tile on M100000003
    stem_bad = "M100000003_00002_image"
    Image.new("L", (64, 64), 35).save(extracted / "train/images" / f"{stem_bad}.png")
    (extracted / "train/labels" / f"{stem_bad}.txt").write_text("0 0.1 0.1 0.5 0.5 0.5 0.1 0.1 0.5\n", encoding="utf-8")

    s1.audit(extracted, manifests)

    raw_inv = {
        "M100000001": {
            "raw_category": "moon", "raw_site": "craterA", "crs_wkt": "MOON_WKT",
            "crs_params": {"geogcs": "GCS_MOON", "projection": "Equidistant_Cylindrical"},
            "mapped_tile_polygons": 1, "mapped_area_km2": 0.1, "projected_tile_gsd_m_per_px": 0.5,
            "lonlat_bbox": {"west_lon": 10.0, "south_lat": 10.0, "east_lon": 10.05, "north_lat": 10.05},
        },
        "M100000002": {
            "raw_category": "coldspots", "raw_site": "craterA", "crs_wkt": "MOON_WKT",
            "crs_params": {"geogcs": "GCS_MOON", "projection": "Equidistant_Cylindrical"},
            "mapped_tile_polygons": 1, "mapped_area_km2": 0.1, "projected_tile_gsd_m_per_px": 0.5,
            "lonlat_bbox": {"west_lon": 10.02, "south_lat": 10.02, "east_lon": 10.07, "north_lat": 10.07},
        },
        "M100000003": {
            "raw_category": "moon", "raw_site": "craterB", "crs_wkt": "MOON_WKT",
            "crs_params": {"geogcs": "GCS_MOON", "projection": "Equidistant_Cylindrical"},
            "mapped_tile_polygons": 2, "mapped_area_km2": 0.2, "projected_tile_gsd_m_per_px": 0.6,
            "lonlat_bbox": {"west_lon": 30.0, "south_lat": -10.0, "east_lon": 30.05, "north_lat": -9.95},
        },
        "M100000004": {
            "raw_category": "moon", "raw_site": "craterC", "crs_wkt": "MOON_WKT",
            "crs_params": {"geogcs": "GCS_MOON", "projection": "Equidistant_Cylindrical"},
            "mapped_tile_polygons": 1, "mapped_area_km2": 0.1, "projected_tile_gsd_m_per_px": 0.7,
            "lonlat_bbox": {"west_lon": 50.0, "south_lat": 20.0, "east_lon": 50.05, "north_lat": 20.05},
        },
        "M100000005": {
            "raw_category": "moon", "raw_site": "craterD", "crs_wkt": "MOON_WKT",
            "crs_params": {"geogcs": "GCS_MOON", "projection": "Equidistant_Cylindrical"},
            "mapped_tile_polygons": 1, "mapped_area_km2": 0.1, "projected_tile_gsd_m_per_px": 0.8,
            "lonlat_bbox": {"west_lon": 70.0, "south_lat": -20.0, "east_lon": 70.05, "north_lat": -19.95},
        },
        "M100000006": {
            "raw_category": "moon", "raw_site": "craterE", "crs_wkt": "MOON_WKT",
            "crs_params": {"geogcs": "GCS_MOON", "projection": "Equidistant_Cylindrical"},
            "mapped_tile_polygons": 1, "mapped_area_km2": 0.1, "projected_tile_gsd_m_per_px": 0.9,
            "lonlat_bbox": {"west_lon": 90.0, "south_lat": 0.0, "east_lon": 90.05, "north_lat": 0.05},
        },
        "ESP_999999_1000_RED": {
            "raw_category": "mars", "raw_site": "ESP_999999_1000", "crs_wkt": "MARS_WKT",
            "crs_params": {"geogcs": "GCS_MARS", "projection": "Equidistant_Cylindrical"},
            "projected_tile_gsd_m_per_px": 0.25,
        },
    }
    lroc_meta = {}
    for sid, lon in [("M100000001", 10.0), ("M100000002", 10.02), ("M100000003", 30.0), ("M100000004", 50.0), ("M100000005", 70.0), ("M100000006", 90.0)]:
        lroc_meta[sid] = {
            f"{sid}LE": {
                "Product": f"{sid}LE", "Target name": "MOON", "Resolution": "0.5",
                "Scaled pixel width": "0.5", "Scaled pixel height": "0.5", "Incidence angle": "40.0",
                "Center latitude": "10.0", "Center longitude": str(lon),
                "Upper left longitude": str(lon), "Upper left latitude": "10.0",
                "Upper right longitude": str(lon + 0.05), "Upper right latitude": "10.0",
                "Lower right longitude": str(lon + 0.05), "Lower right latitude": "10.05",
                "Lower left longitude": str(lon), "Lower left latitude": "10.05",
            }
        }
    hirise_meta = {"ESP_999999_1000_RED": {"observation_id": "ESP_999999_1000", "target": "MARS"}}
    sources_json = {"primary": {"license_verified": True}, "demo": {"overlaps_training_sources": False}}

    (meta / "raw_archive_inventory.json").write_text(json.dumps(raw_inv), encoding="utf-8")
    (meta / "lroc_pds_metadata.json").write_text(json.dumps(lroc_meta), encoding="utf-8")
    (meta / "hirise_pds_metadata.json").write_text(json.dumps(hirise_meta), encoding="utf-8")
    (meta / "sources.json").write_text(json.dumps(sources_json), encoding="utf-8")
    return extracted, manifests, meta, prepared, sample


class Stage01BTests(unittest.TestCase):
    def test_classification_missing_metadata_and_quarantine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extracted, manifests, meta, prepared, sample = _make_synthetic_workspace(root)
            res = s1b.run_curation(
                extracted_root=extracted,
                manifest_dir=manifests,
                meta_dir=meta,
                prepared_dir=prepared,
                sample_dir=sample,
                data_card_path=root / "data_card.md",
                seed=42,
            )
            # 1) Source classification & missing metadata handling
            stats = res["planetary_statistics"]
            self.assertEqual(stats["unresolved_source_count"], 1)
            unresolved = s1b._read_csv(manifests / "unresolved_sources.csv")
            self.assertEqual([u["source_id"] for u in unresolved], ["unresolved_src"])
            self.assertEqual(stats["by_body"]["moon"]["sources"], 6)
            self.assertEqual(stats["by_body"]["mars"]["sources"], 1)

            # 2) Polygon validation & quarantine (extracted files preserved)
            q_report = res["quality_report"]
            self.assertEqual(q_report["lunar_images_quarantined"], 1)
            self.assertFalse(q_report["extracted_dataset_modified"])

            # 3) Geographic grouping merges overlapping M100000001 (moon) + M100000002 (coldspots)
            split_rep = res["split_validation_report"]
            self.assertTrue(split_rep["leakage_free"])
            self.assertEqual(split_rep["coldspots_in_eval_splits"], 0)
            self.assertEqual(len(split_rep["merged_overlap_pairs"]), 1)

            # 4) G0 gate must remain REVIEW_REQUIRED and prepare must reject unreviewed sources
            self.assertFalse(res["g0_readiness_report"]["g0_passed"])
            with self.assertRaises(ValueError):
                s1.prepare(extracted, manifests, prepared)

    def test_duplicate_detection_and_approved_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extracted, manifests, meta, prepared, sample = _make_synthetic_workspace(root)
            s1b.run_curation(
                extracted_root=extracted,
                manifest_dir=manifests,
                meta_dir=meta,
                prepared_dir=prepared,
                sample_dir=sample,
                data_card_path=root / "data_card.md",
                seed=42,
            )
            # Remove unresolved & quarantined row from tile_audit + approve review -> export succeeds
            tile_rows = [
                r for r in s1b._read_csv(manifests / "tile_audit.csv")
                if r["source_id"] != "unresolved_src" and not r["issues"]
            ]
            s1.write_csv(manifests / "tile_audit.csv", list(tile_rows[0]), tile_rows)
            rev_rows = []
            for r in s1b._read_csv(manifests / "source_review.csv"):
                if r["source_id"] == "unresolved_src":
                    r["body"] = "exclude"
                elif r["body"] == "moon":
                    r["coverage_review"] = "complete"
                    r["provenance"] = "mixed_reviewed" if r["split"] == "train" else "manual_reviewed"
                rev_rows.append(r)
            s1.write_csv(manifests / "source_review.csv", s1.GROUP_FIELDS, rev_rows)

            s1.prepare(extracted, manifests, prepared)
            self.assertTrue((prepared / "data.yaml").is_file())
            self.assertTrue((prepared / "split_report.json").is_file())

            # Inject exact byte duplicate into tile_audit and verify prepare rejects it
            dup_row = dict(tile_rows[0])
            dup_row["image"] = tile_rows[1]["image"]
            dup_row["label"] = tile_rows[1]["label"]
            dup_row["source_id"] = tile_rows[1]["source_id"]
            dup_row["image_sha256"] = tile_rows[0]["image_sha256"]
            s1.write_csv(manifests / "tile_audit.csv", list(tile_rows[0]), tile_rows + [dup_row])
            with self.assertRaisesRegex(ValueError, "Duplicate image bytes"):
                s1.prepare(extracted, manifests, root / "prepared_dup")

    def test_real_workspace_prepare_gate_enforced(self):
        """Ensure real unreviewed Stage 01B manifests do not bypass stage01.py prepare."""
        if not (Path("scientific_data/manifests/source_review.csv")).is_file():
            self.skipTest("Real manifests not present")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                s1.prepare(
                    s1b.EXTRACTED_DIR,
                    s1b.MANIFEST_DIR,
                    Path(tmp) / "should_not_export",
                )


if __name__ == "__main__":
    unittest.main()
