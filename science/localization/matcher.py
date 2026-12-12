"""Local feature matching using SuperPoint+LightGlue (when available) or OpenCV SIFT."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class FeatureMatchOutput:
    src_pts: np.ndarray  # (N, 2) float32 in query image pixel coords
    dst_pts: np.ndarray  # (N, 2) float32 in reference tile pixel coords
    good_matches_count: int
    query_keypoints_count: int
    ref_keypoints_count: int
    matcher_backend: str


def _try_lightglue_match(query_gray: np.ndarray, ref_gray: np.ndarray) -> FeatureMatchOutput | None:
    """Use SuperPoint + LightGlue if installed locally with cached weights."""
    try:
        import torch  # noqa: F401
        from lightglue import LightGlue, SuperPoint  # type: ignore[import-not-found]
        from lightglue.utils import rbd  # type: ignore[import-not-found]
    except Exception:
        return None

    try:
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        extractor = SuperPoint(max_num_keypoints=1024).eval().to(device)
        matcher = LightGlue(features="superpoint").eval().to(device)

        q_t = torch.from_numpy(query_gray.astype(np.float32) / 255.0)[None, None].to(device)
        r_t = torch.from_numpy(ref_gray.astype(np.float32) / 255.0)[None, None].to(device)

        with torch.no_grad():
            feats0 = extractor.extract(q_t)
            feats1 = extractor.extract(r_t)
            matches01 = matcher({"image0": feats0, "image1": feats1})
            feats0_b, feats1_b, matches01_b = [rbd(x) for x in [feats0, feats1, matches01]]
            matches = matches01_b["matches"]
            pts0 = feats0_b["keypoints"][matches[..., 0]].cpu().numpy().astype(np.float32)
            pts1 = feats1_b["keypoints"][matches[..., 1]].cpu().numpy().astype(np.float32)

        return FeatureMatchOutput(
            src_pts=pts0,
            dst_pts=pts1,
            good_matches_count=int(len(pts0)),
            query_keypoints_count=int(feats0_b["keypoints"].shape[0]),
            ref_keypoints_count=int(feats1_b["keypoints"].shape[0]),
            matcher_backend="superpoint+lightglue",
        )
    except Exception:
        return None


def match_local_features(
    query_gray: np.ndarray,
    ref_gray: np.ndarray,
    ratio_thresh: float = 0.78,
    prefer_lightglue: bool = True,
) -> FeatureMatchOutput:
    """Match local keypoints between query image and reference tile."""
    if prefer_lightglue:
        lg = _try_lightglue_match(query_gray, ref_gray)
        if lg is not None:
            return lg

    sift = cv2.SIFT_create(nfeatures=2500)
    kp_q, des_q = sift.detectAndCompute(query_gray, None)
    kp_r, des_r = sift.detectAndCompute(ref_gray, None)

    if des_q is None or des_r is None or len(kp_q) < 4 or len(kp_r) < 4:
        return FeatureMatchOutput(
            src_pts=np.zeros((0, 2), dtype=np.float32),
            dst_pts=np.zeros((0, 2), dtype=np.float32),
            good_matches_count=0,
            query_keypoints_count=len(kp_q) if kp_q else 0,
            ref_keypoints_count=len(kp_r) if kp_r else 0,
            matcher_backend="opencv_sift",
        )

    bf = cv2.BFMatcher(cv2.NORM_L2)
    raw_matches = bf.knnMatch(des_q, des_r, k=2)
    good = []
    for pair in raw_matches:
        if len(pair) < 2:
            continue
        m, n = pair[0], pair[1]
        if m.distance < ratio_thresh * n.distance:
            good.append(m)

    src_pts = np.float32([kp_q[m.queryIdx].pt for m in good]).reshape(-1, 2) if good else np.zeros((0, 2), dtype=np.float32)
    dst_pts = np.float32([kp_r[m.trainIdx].pt for m in good]).reshape(-1, 2) if good else np.zeros((0, 2), dtype=np.float32)

    return FeatureMatchOutput(
        src_pts=src_pts,
        dst_pts=dst_pts,
        good_matches_count=len(good),
        query_keypoints_count=len(kp_q),
        ref_keypoints_count=len(kp_r),
        matcher_backend="opencv_sift",
    )
