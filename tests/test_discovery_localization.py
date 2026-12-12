"""Tests for LUNARIS Discovery Mode AI localization & manual spatial registration."""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np
import pytest

import sqlite3
from science.localization.atlas import (
    compute_unique_mapped_area_m2,
    delete_discovery_registration_db,
    list_discovery_registrations_db,
    pixel_to_lonlat,
    upsert_discovery_registration,
)
from science.localization.pipeline import LunarLocalizationPipeline, compute_manual_registration
from science.localization.reference_index import APOLLO17_BOUNDS_LONLAT, APOLLO17_ORTHO_PATH


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 1_737_400.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def test_ai_localization_apollo17_variants_and_rejection(tmp_path: Path) -> None:
    pipe = LunarLocalizationPipeline()
    idx = pipe.ensure_loaded(fetch_remote_trek=False)
    assert len(idx.regions) >= 1
    assert len(idx.tiles) >= 10

    a17 = cv2.imread(str(APOLLO17_ORTHO_PATH), cv2.IMREAD_GRAYSCALE)
    assert a17 is not None
    h, w = a17.shape
    west, south, east, north = APOLLO17_BOUNDS_LONLAT

    x0, y0, cw, ch = 200, 120, 400, 400
    crop = a17[y0 : y0 + ch, x0 : x0 + cw]
    gt_lon = west + ((x0 + cw / 2) / w) * (east - west)
    gt_lat = north - ((y0 + ch / 2) / h) * (north - south)

    # 1. Stripped PNG crop
    p_crop = tmp_path / "stripped_crop.png"
    cv2.imwrite(str(p_crop), crop)
    r1 = pipe.localize_image(p_crop)
    assert r1.status == "REGISTERED"
    assert r1.region_id == "apollo17_taurus_littrow"
    assert r1.inlier_count >= 50
    assert _haversine_m(gt_lon, gt_lat, r1.center_lon_deg, r1.center_lat_deg) < 5.0

    # 2. Rotated 37 deg crop
    m_rot = cv2.getRotationMatrix2D((cw / 2, ch / 2), 37.0, 1.0)
    rot = cv2.warpAffine(crop, m_rot, (cw, ch))
    p_rot = tmp_path / "rot37.png"
    cv2.imwrite(str(p_rot), rot)
    r2 = pipe.localize_image(p_rot)
    assert r2.status == "REGISTERED"
    assert abs(r2.estimated_orientation_deg - 37.0) < 2.0
    assert _haversine_m(gt_lon, gt_lat, r2.center_lon_deg, r2.center_lat_deg) < 5.0

    # 3. Downscaled 0.5x crop (different resolution)
    down = cv2.resize(crop, (200, 200), interpolation=cv2.INTER_AREA)
    p_down = tmp_path / "downscale.png"
    cv2.imwrite(str(p_down), down)
    r3 = pipe.localize_image(p_down)
    assert r3.status == "REGISTERED"
    assert r3.estimated_gsd_m_per_px == pytest.approx(1.2, abs=0.1)
    assert _haversine_m(gt_lon, gt_lat, r3.center_lon_deg, r3.center_lat_deg) < 5.0

    # 4. Out-of-coverage synthetic image must be REJECTED
    rng = np.random.default_rng(123)
    fake = cv2.GaussianBlur(rng.integers(25, 230, size=(320, 320), dtype=np.uint8), (7, 7), 1.5)
    p_fake = tmp_path / "outside.png"
    cv2.imwrite(str(p_fake), fake)
    r4 = pipe.localize_image(p_fake)
    assert r4.status == "REJECTED"
    assert r4.bounds_lonlat_deg is None
    assert r4.rejection_reason is not None


def test_manual_registration_control_points_and_transform() -> None:
    region = {
        "region_id": "apollo17_taurus_littrow",
        "name": "Apollo 17 — Taurus–Littrow",
        "bounds_lonlat_deg": list(APOLLO17_BOUNDS_LONLAT),
    }
    w, s, e, n = APOLLO17_BOUNDS_LONLAT
    cps = [
        {"query_x": 0, "query_y": 0, "ref_lon": w, "ref_lat": n},
        {"query_x": 400, "query_y": 0, "ref_lon": e, "ref_lat": n},
        {"query_x": 400, "query_y": 400, "ref_lon": e, "ref_lat": s},
        {"query_x": 0, "query_y": 400, "ref_lon": w, "ref_lat": s},
    ]
    res_cp = compute_manual_registration(region, 400, 400, control_points=cps)
    assert res_cp["status"] == "REGISTERED"
    assert res_cp["method"] == "manual_control_points"
    assert res_cp["rmse_meters"] < 0.1

    res_tf = compute_manual_registration(
        region,
        400,
        400,
        transform={"offset_x_frac": 0.1, "offset_y_frac": -0.05, "scale": 0.4, "rotation_deg": 15.0},
    )
    assert res_tf["status"] == "REGISTERED"
    assert res_tf["method"] == "manual_transform"
    assert res_tf["estimated_orientation_deg"] == 15.0

    # Collinear points must fail validation
    with pytest.raises(ValueError, match="collinear"):
        compute_manual_registration(
            region,
            400,
            400,
            control_points=[
                {"query_x": 0, "query_y": 0, "ref_lon": w, "ref_lat": n},
                {"query_x": 100, "query_y": 100, "ref_lon": (w + e) / 2, "ref_lat": (s + n) / 2},
                {"query_x": 200, "query_y": 200, "ref_lon": e, "ref_lat": s},
            ],
        )


def test_sqlite_persistence_and_spatial_union_no_double_counting(tmp_path: Path) -> None:
    db_file = tmp_path / "test_discovery.sqlite3"
    with sqlite3.connect(str(db_file)) as conn:
        upsert_discovery_registration(
            conn,
            {
                "dataset_id": "ds_1",
                "dataset_name": "Discovery 1",
                "method": "ai_faiss_opencv_sift_ransac",
                "status": "REGISTERED",
                "confidence": 0.95,
                "bounds_lonlat_deg": [30.76, 20.18, 30.78, 20.20],
                "footprint_polygon": [[30.76, 20.18], [30.78, 20.18], [30.78, 20.20], [30.76, 20.20], [30.76, 20.18]],
                "center_lon_deg": 30.77,
                "center_lat_deg": 20.19,
            },
        )
        upsert_discovery_registration(
            conn,
            {
                "dataset_id": "ds_2",
                "dataset_name": "Discovery 2 (Duplicate Footprint)",
                "method": "manual_transform",
                "status": "REGISTERED",
                "confidence": 0.65,
                "bounds_lonlat_deg": [30.76, 20.18, 30.78, 20.20],
                "footprint_polygon": [[30.76, 20.18], [30.78, 20.18], [30.78, 20.20], [30.76, 20.20], [30.76, 20.18]],
                "center_lon_deg": 30.77,
                "center_lat_deg": 20.19,
            },
        )

    # Re-open DB to verify persistence across restarts
    with sqlite3.connect(str(db_file)) as conn2:
        items = list_discovery_registrations_db(conn2)
        assert len(items) == 2
        area_single = compute_unique_mapped_area_m2([items[0]["footprint_polygon"]])
        area_union = compute_unique_mapped_area_m2([i["footprint_polygon"] for i in items])
        assert area_single > 100_000.0
        assert area_union == pytest.approx(area_single, rel=1e-6)
        assert delete_discovery_registration_db(conn2, "ds_1") is True
        assert len(list_discovery_registrations_db(conn2)) == 1

    lon_c, lat_c = pixel_to_lonlat(200, 200, 400, 400, [30.76, 20.18, 30.78, 20.20], 0.0)
    assert lon_c == pytest.approx(30.77, abs=1e-6)
    assert lat_c == pytest.approx(20.19, abs=1e-6)


def test_pds_lroc_observation_id_extraction_and_coord_norm() -> None:
    from science.localization.pds_lroc import (
        _norm_lon_180,
        _parse_wkt_polygon,
        extract_lroc_observation_id,
    )

    assert extract_lroc_observation_id("000046_M104827900_0520_image") == "M104827900"
    assert extract_lroc_observation_id("000034_M186654867_1692_image.png") == "M186654867"
    assert extract_lroc_observation_id("M1221383405LC.IMG") == "M1221383405LC"
    assert extract_lroc_observation_id("manual 1") is None
    assert extract_lroc_observation_id(None) is None

    assert _norm_lon_180(312.3455) == pytest.approx(-47.6545, abs=1e-4)
    poly = _parse_wkt_polygon("POLYGON ((312.31 -26.8, 312.38 -26.8, 312.38 -26.2, 312.31 -26.2, 312.31 -26.8))")
    assert poly is not None
    assert len(poly) == 5
    assert poly[0][0] == pytest.approx(-47.69, abs=1e-4)


