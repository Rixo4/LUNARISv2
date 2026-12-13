"""Calibration & regression tests for the offline Lunar Image Validation Gate."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from science.geospatial.lunar_domain_gate import validate_lunar_domain_image

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_non_lunar_samples() -> list[tuple[str, Image.Image]]:
    rng = np.random.default_rng(42)
    samples: list[tuple[str, Image.Image]] = []

    # 1. Reddish-orange Martian surface terrain
    mars = np.clip(
        np.stack(
            [
                rng.normal(195, 22, (256, 256)),
                rng.normal(102, 18, (256, 256)),
                rng.normal(58, 12, (256, 256)),
            ],
            axis=-1,
        ),
        0,
        255,
    ).astype(np.uint8)
    samples.append(("mars_red_terrain", Image.fromarray(mars)))

    # 2. Earth green forest / landscape
    forest = np.clip(
        np.stack(
            [
                rng.normal(48, 16, (256, 256)),
                rng.normal(135, 28, (256, 256)),
                rng.normal(52, 14, (256, 256)),
            ],
            axis=-1,
        ),
        0,
        255,
    ).astype(np.uint8)
    samples.append(("earth_forest", Image.fromarray(forest)))

    # 3. Earth desert sand dunes
    desert = np.clip(
        np.stack(
            [
                rng.normal(218, 18, (256, 256)),
                rng.normal(175, 16, (256, 256)),
                rng.normal(112, 14, (256, 256)),
            ],
            axis=-1,
        ),
        0,
        255,
    ).astype(np.uint8)
    samples.append(("earth_desert", Image.fromarray(desert)))

    # 4. Grayscale urban street grid / building facade
    urban = Image.new("L", (256, 256), 210)
    draw = ImageDraw.Draw(urban)
    for x in range(16, 256, 32):
        draw.rectangle([x, 0, x + 6, 256], fill=60)
    for y in range(16, 256, 32):
        draw.rectangle([0, y, 256, y + 6], fill=60)
    samples.append(("grayscale_urban_grid", urban.convert("RGB")))

    # 5. Grayscale document / chart graphic
    doc = Image.new("L", (256, 256), 245)
    d2 = ImageDraw.Draw(doc)
    for y in range(24, 220, 20):
        d2.rectangle([24, y, 220, y + 6], fill=30)
    samples.append(("grayscale_document", doc.convert("RGB")))

    return samples


def test_lunar_domain_gate_accepts_genuine_lunar_images() -> None:
    lunar_dir = REPO_ROOT / "manual_test_images"
    lunar_files = sorted(
        p for p in lunar_dir.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".tif", ".tiff"}
    )
    assert len(lunar_files) >= 50
    rejected = []
    for p in lunar_files:
        res = validate_lunar_domain_image(p)
        if not res.accepted:
            rejected.append((p.name, res.outcome, res.lunar_probability, res.top_non_lunar_category))

    frr = len(rejected) / len(lunar_files)
    assert frr <= 0.04, f"False rejection rate too high ({frr:.2%}): {rejected[:5]}"


def test_lunar_domain_gate_rejects_non_lunar_images() -> None:
    samples = _make_non_lunar_samples()
    false_accepts = []
    for name, img in samples:
        res = validate_lunar_domain_image(img)
        if res.accepted:
            false_accepts.append((name, res.outcome, res.lunar_probability))
    far = len(false_accepts) / len(samples)
    assert far == 0.0, f"False acceptance on non-lunar samples: {false_accepts}"
