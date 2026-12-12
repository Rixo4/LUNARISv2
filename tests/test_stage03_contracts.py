"""Contract tests verifying Stage 02 -> Stage 03 handoff interfaces without Stage 03 raster execution."""
from __future__ import annotations

import unittest

import numpy as np

from ml.hazard import HazardThresholds, Stage02PerceptionEnvelope
from ml.inference.engine import LunarBoulderDetector
from ml.utils.env import get_repo_root


class Stage03ContractTests(unittest.TestCase):
    def test_stage02_envelope_handoff_preserves_g1_status_and_crs(self):
        root = get_repo_root()
        det = LunarBoulderDetector(repo_root=root, device="cpu")
        img = np.full((128, 128, 3), 100, dtype=np.uint8)
        out = det.predict(img, profile="quick_scan", gsd_m_per_px=0.6)
        env = Stage02PerceptionEnvelope(
            source_image_id="apollo17_sample",
            model_id=out["model_id"],
            checkpoint_sha256=out["checkpoint_sha256"],
            profile_id=out["profile"]["profile_id"],
            gsd_m_per_px=0.6,
            detections=out["detections"],
        )
        self.assertEqual(env.g1_status, "G1_NOT_PASSED_FALLBACK_ACTIVE")
        self.assertEqual(env.crs_wkt_or_id, "IAU_2015:30100")
        self.assertFalse(env.scientifically_optimized)
        th = HazardThresholds()
        self.assertEqual(th.window_size_m, 10.0)
        self.assertEqual(th.min_resolvable_px, 5.0)


if __name__ == "__main__":
    unittest.main()
