"""Automated Test Suite for Stage 04D (LUNARIS STREAM):
- 19-layer Visualization Registry & honest availability states
- Scientific Colormaps (Green/Amber/Red/Grey UNKNOWN, alpha=0 NoData)
- Cloud Optimized GeoTIFF (COG) generation via .venv-geo with nearest vs average resampling & exact value parity
- Lunar Region-Local Pyramid Tile Delivery (`lunaris-local-pyramid-v1`), edge transparency, bounds checks & revision/threshold caching
- Multi-layer Point Scientific Inspection (never interpolates missing terrain)
- Filtered Vector Delivery (`full`, `centroid`, `simplified` preserving authoritative metrics)
- Cesium-compatible Lunar Terrain Metadata & Grid Contract
"""
from __future__ import annotations

import io
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from backend.core.config import BackendSettings
from backend.main import create_app
from backend.services.colormap import DISCRETE_PALETTES, colorize_scientific_array
from backend.services.tile_service import compute_zoom_levels


def _wait_job(client: TestClient, job_id: str, timeout_sec: float = 120.0) -> dict[str, Any]:
    deadline = time.perf_counter() + timeout_sec
    while time.perf_counter() < deadline:
        r = client.get(f"/v1/jobs/{job_id}")
        assert r.status_code == 200
        j = r.json()
        if j["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            return j
        time.sleep(0.2)
    raise AssertionError(f"Timeout waiting for job {job_id}")


def test_d01_colormap_nodata_transparency_and_unknown_distinction() -> None:
    arr = np.array([[0, 1], [2, 3], [255, 0]], dtype=np.uint8)
    rgba = colorize_scientific_array(
        arr,
        layer_id="hazard_classification",
        kind="categorical",
        nodata_value=255,
        opacity=0.90,
    )
    assert rgba.shape == (3, 2, 4)
    # 0=LOW (green), 1=CAUTION (amber), 2=HIGH (red), 3=UNKNOWN (neutral grey, R==148 != Green R==34)
    assert rgba[0, 0, 1] > rgba[0, 0, 0]  # Green dominant for LOW
    assert rgba[1, 0, 0] > rgba[1, 0, 1]  # Red dominant for HIGH
    assert tuple(rgba[1, 1, :3]) == tuple(DISCRETE_PALETTES["hazard_classification"][3][2][:3])
    assert rgba[2, 0, 3] == 0  # NoData MUST be transparent alpha=0


def test_d02_apollo17_layers_tiles_cog_inspection_terrain_and_vector_simplification(tmp_path: Path) -> None:
    cfg = BackendSettings(
        runtime_data_dir=tmp_path / "stream_rt",
        environment="test",
        auth_mode="local_demo",
        worker_concurrency=1,
    )
    app = create_app(cfg, start_worker=True)
    with TestClient(app) as client:
        # 1. Run cached Apollo 17 analysis (research mode)
        acc = client.post(
            "/v1/analyses",
            json={
                "dataset_id": "apollo17",
                "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                "inference_profile": "regional_scan",
                "execution_mode": "research",
                "reuse_cached_detections": True,
            },
        )
        assert acc.status_code == 202
        aid = acc.json()["analysis_id"]
        job = _wait_job(client, acc.json()["job_id"])
        assert job["status"] == "COMPLETED", job

        # 2. Layer Registry lists all 19 Stage 04D layers cleanly
        reg = client.get(f"/v1/analyses/{aid}/layers").json()
        assert reg["total_layers"] == 19
        by_id = {l["layer_id"]: l for l in reg["layers"]}
        assert by_id["orthomosaic"]["crs_id"] == "IAU_2015:30100"
        assert by_id["hazard_classification"]["raster_kind"] == "categorical"
        assert by_id["unknown_reason_mask"]["raster_kind"] == "bitmask"
        assert by_id["shadow_photometry"]["availability_status"] == "MISSING_REQUIRED_DATA"
        assert by_id["population_model"]["availability_status"] == "INSUFFICIENT_EVIDENCE"

        # 3. Metadata, Legend & Preview caching (style change MUST NOT rerun AI!)
        meta_haz = client.get(f"/v1/analyses/{aid}/layers/hazard_classification/metadata").json()
        assert meta_haz["tile_scheme"]["earth_web_mercator_used"] is False
        assert meta_haz["tile_scheme"]["coordinate_origin"] == "top_left_pixel_(0,0)"

        leg = client.get(f"/v1/analyses/{aid}/layers/hazard_classification/legend").json()
        assert leg["kind"] == "categorical" and leg["nodata_rendering"] == "transparent_alpha_0"

        p1 = client.get(f"/v1/analyses/{aid}/layers/boulder_density/preview?palette=viridis&max_dim=256")
        assert p1.status_code == 200 and p1.headers["X-Preview-Cache"] == "MISS"
        assert p1.content[:8] == b"\x89PNG\r\n\x1a\n"
        p2 = client.get(f"/v1/analyses/{aid}/layers/boulder_density/preview?palette=viridis&max_dim=256")
        assert p2.status_code == 200 and p2.headers["X-Preview-Cache"] == "HIT"
        # Different palette renders cleanly from cache/colorizer without AI rerun
        p3 = client.get(f"/v1/analyses/{aid}/layers/boulder_density/preview?palette=inferno&max_dim=256")
        assert p3.status_code == 200 and p3.content != p2.content

        # 4. Lunar Pyramid Tile Delivery: orthomosaic 840x840 (z=0..2), MISS->HIT, bounds reject
        ortho_scheme = compute_zoom_levels(840, 840, 256)
        assert ortho_scheme["max_zoom"] == 2
        t1 = client.get(f"/v1/analyses/{aid}/layers/orthomosaic/tiles/2/0/0")
        assert t1.status_code == 200 and t1.headers["X-Tile-Cache"] == "MISS"
        with Image.open(io.BytesIO(t1.content)) as tile_im:
            assert tile_im.size == (256, 256) and tile_im.mode == "RGBA"
        t2 = client.get(f"/v1/analyses/{aid}/layers/orthomosaic/tiles/2/0/0")
        assert t2.status_code == 200 and t2.headers["X-Tile-Cache"] == "HIT"
        assert t2.headers["ETag"] == t1.headers["ETag"]

        # Edge tile (2, 3, 3) covers px 768..840 -> remaining margin MUST be transparent alpha=0
        t_edge = client.get(f"/v1/analyses/{aid}/layers/orthomosaic/tiles/2/3/3")
        assert t_edge.status_code == 200
        with Image.open(io.BytesIO(t_edge.content)) as edge_im:
            arr_edge = np.array(edge_im)
            assert arr_edge[-1, -1, 3] == 0

        # Invalid out-of-bounds / oversized tiles rejected strictly
        assert client.get(f"/v1/analyses/{aid}/layers/orthomosaic/tiles/9/0/0").status_code == 400
        assert client.get(f"/v1/analyses/{aid}/layers/orthomosaic/tiles/2/0/0?tile_size_px=1024").status_code == 400

        # Hazard tile invalidation on threshold change (MISS again for hazards, HIT preserved for orthomosaic!)
        ht0 = client.get(f"/v1/analyses/{aid}/layers/hazard_classification/tiles/0/0/0")
        assert ht0.status_code == 200 and ht0.headers["X-Tile-Cache"] == "MISS"
        recalc = client.post(
            f"/v1/analyses/{aid}/hazards/recalculate",
            json={"config_version": "stream-inval-test", "diameter_low_upper_m": 1.2},
        )
        assert recalc.status_code == 200 and recalc.json()["ai_inference_reexecuted"] is False
        ht1 = client.get(f"/v1/analyses/{aid}/layers/hazard_classification/tiles/0/0/0")
        assert ht1.status_code == 200 and ht1.headers["X-Tile-Cache"] == "MISS"
        t_ortho_still_hit = client.get(f"/v1/analyses/{aid}/layers/orthomosaic/tiles/2/0/0")
        assert t_ortho_still_hit.headers["X-Tile-Cache"] == "HIT"

        # 5. COG Conversion & Validation (.venv-geo) for categorical (nearest) & continuous DEM (average)
        cog_haz = client.post(f"/v1/analyses/{aid}/layers/hazard_classification/cog")
        assert cog_haz.status_code == 201, cog_haz.text
        vh = cog_haz.json()["validation"]
        assert vh["is_tiled"] is True
        assert vh["image_structure"].get("LAYOUT") == "COG"
        assert vh["overview_resampling"] == "nearest"
        assert vh["exact_numeric_match"] is True
        assert vh["crs_preserved"] is True

        cog_dem = client.post(f"/v1/analyses/{aid}/layers/dem_elevation/cog")
        assert cog_dem.status_code == 201, cog_dem.text
        vd = cog_dem.json()["validation"]
        assert vd["overview_resampling"] == "average"
        assert vd["exact_numeric_match"] is True

        # 6. Multi-layer point scientific inspection & Terrain grid contract
        insp = client.get(f"/v1/analyses/{aid}/layers/dem_elevation/inspect?row=20&col=20").json()
        assert insp["crs_id"] == "IAU_2015:30100"
        assert insp["measurements"]["elevation_m"] is not None
        assert insp["measurements"]["slope_deg"] is not None
        assert insp["lunar_lon_lat_deg"] is not None

        tmeta = client.get(f"/v1/analyses/{aid}/terrain/metadata").json()
        assert tmeta["available"] is True
        assert tmeta["lunar_reference_radius_m"] == pytest.approx(1_737_400.0)
        assert tmeta["resolves_individual_boulders"] is False
        assert tmeta["boulder_heights_fabricated"] is False
        tgrid = client.get(f"/v1/analyses/{aid}/terrain/grid?stride=4").json()
        assert len(tgrid["elevation_grid_m"]) > 0

        # 7. Filtered Boulder Vector Delivery (`full` vs `centroid` vs `simplified` display mode)
        b_simp = client.get(
            f"/v1/analyses/{aid}/boulders/spatial?geometry_mode=simplified&simplify_tolerance_px=2.0&limit=10"
        ).json()
        assert b_simp["type"] == "LunarFeatureCollection"
        assert len(b_simp["features"]) == 10
        props0 = b_simp["features"][0]["properties"]
        assert props0["geometry_precision"] == "simplified_display_only"
        assert props0["authoritative_area_m2"] > 0

        b_cent = client.get(f"/v1/analyses/{aid}/boulders/spatial?geometry_mode=centroid&limit=5").json()
        assert b_cent["features"][0]["geometry"]["type"] == "Point"


def test_d03_missing_terrain_honesty_on_tier_b_upload(tmp_path: Path) -> None:
    cfg = BackendSettings(
        runtime_data_dir=tmp_path / "tierb_rt",
        environment="test",
        auth_mode="local_demo",
        worker_concurrency=1,
    )
    app = create_app(cfg, start_worker=True)
    # Create clean Tier-B PNG without DEM
    arr = np.full((192, 192), 120, dtype=np.uint8)
    im = Image.fromarray(arr, mode="L").convert("RGB")
    ImageDraw.Draw(im).ellipse([70, 70, 96, 96], fill=(35, 35, 35))
    buf = io.BytesIO()
    im.save(buf, format="PNG")

    with TestClient(app) as client:
        up = client.post(
            "/v1/datasets/upload",
            data={"dataset_name": "No-DEM TierB Patch", "assumed_gsd_m_per_px": "0.5"},
            files={"file": ("patch.png", buf.getvalue(), "image/png")},
        ).json()
        acc = client.post(
            "/v1/analyses",
            json={
                "dataset_id": up["dataset"]["dataset_id"],
                "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                "inference_profile": "quick_scan",
                "execution_mode": "essential",
                "reuse_cached_detections": False,
            },
        ).json()
        job = _wait_job(client, acc["job_id"])
        assert job["status"] == "COMPLETED"
        aid = acc["analysis_id"]

        # DEM layer MUST report MISSING_REQUIRED_DATA and NEVER fabricate elevation
        reg = {l["layer_id"]: l for l in client.get(f"/v1/analyses/{aid}/layers").json()["layers"]}
        assert reg["dem_elevation"]["availability_status"] == "MISSING_REQUIRED_DATA"
        assert client.get(f"/v1/analyses/{aid}/layers/dem_elevation/preview").status_code == 409

        tmeta = client.get(f"/v1/analyses/{aid}/terrain/metadata").json()
        assert tmeta["available"] is False
        insp = client.get(f"/v1/analyses/{aid}/layers/hazard_classification/inspect?row=5&col=5").json()
        assert insp["measurements"]["elevation_m"] is None
        assert insp["measurements"]["slope_deg"] is None
        assert insp["lunar_lon_lat_deg"] is None
