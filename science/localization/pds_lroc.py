"""Official NASA PDS ODE LROC NAC observation metadata resolver & local cache."""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_PDS_CACHE_DIR = Path(__file__).resolve().parents[2] / "scientific_data" / "reference_index" / "pds_cache"
_LROC_ID_RE = re.compile(r"(M\d{8,10}(?:[LR][EC])?)", re.IGNORECASE)


def extract_lroc_observation_id(text: str | None) -> str | None:
    if not text:
        return None
    m = _LROC_ID_RE.search(str(text))
    if not m:
        return None
    return m.group(1).upper()


def _norm_lon_180(lon: float) -> float:
    x = ((float(lon) + 180.0) % 360.0) - 180.0
    return 180.0 if x == -180.0 and lon > 0 else x


def _parse_wkt_polygon(wkt: str | None) -> list[list[float]] | None:
    if not wkt or "POLYGON" not in wkt.upper():
        return None
    m = re.search(r"\(\(([^)]+)\)\)", wkt)
    if not m:
        return None
    pts: list[list[float]] = []
    for pair in m.group(1).split(","):
        parts = pair.strip().split()
        if len(parts) >= 2:
            try:
                pts.append([round(_norm_lon_180(float(parts[0])), 7), round(float(parts[1]), 7)])
            except ValueError:
                continue
    return pts if len(pts) >= 4 else None


def fetch_pds_lroc_observation(
    obs_id: str,
    cache_dir: Path = DEFAULT_PDS_CACHE_DIR,
) -> dict[str, Any] | None:
    """Query NASA PDS ODE for official LROC NAC observation coordinates & footprint."""
    obs_clean = obs_id.upper()
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{obs_clean}.json"
    if cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if cached and cached.get("bounds_lonlat_deg") and cached.get("variants") and cached["variants"][0].get("browse_url"):
                return cached
        except Exception:
            pass

    for pt in ("CDRNAC4", "EDRNAC4"):
        url = (
            "https://oderest.rsl.wustl.edu/live2/?query=product&results=cmf&output=JSON"
            f"&target=moon&ihid=LRO&iid=LROC&pt={pt}&pdsid=*{obs_clean}*"
        )
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "LUNARIS/3.1"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read())
            prods = (data.get("ODEResults", {}).get("Products") or {})
            if not isinstance(prods, dict):
                continue
            prod_list = prods.get("Product", [])
            if isinstance(prod_list, dict):
                prod_list = [prod_list]
            if not prod_list:
                continue

            def _parse_product(p_obj: dict[str, Any]) -> dict[str, Any]:
                c_lat_ = float(p_obj["Center_latitude"])
                c_lon_ = _norm_lon_180(float(p_obj["Center_longitude"]))
                w_ = _norm_lon_180(float(p_obj["Westernmost_longitude"]))
                e_ = _norm_lon_180(float(p_obj["Easternmost_longitude"]))
                s_ = float(p_obj["Minimum_latitude"])
                n_ = float(p_obj["Maximum_latitude"])
                if w_ > e_:
                    w_, e_ = min(w_, e_), max(w_, e_)
                if abs(e_ - w_) > 180.0:
                    w_, e_ = c_lon_ - 0.08, c_lon_ + 0.08
                poly_ = _parse_wkt_polygon(p_obj.get("Footprint_C0_geometry"))
                if poly_:
                    lons_ = [pt_[0] for pt_ in poly_]
                    lats_ = [pt_[1] for pt_ in poly_]
                    if max(lons_) - min(lons_) < 180.0:
                        w_, e_ = min(lons_), max(lons_)
                        s_, n_ = min(lats_), max(lats_)
                else:
                    poly_ = [[w_, s_], [e_, s_], [e_, n_], [w_, n_], [w_, s_]]
                b_url = None
                p_files = (p_obj.get("Product_files") or {}).get("Product_file") or []
                if isinstance(p_files, dict):
                    p_files = [p_files]
                for pf in p_files:
                    if str(pf.get("Type", "")).lower() == "browse" and str(pf.get("FileName", "")).upper().endswith(".TIF"):
                        b_url = pf.get("URL")
                        break
                if not b_url and p_obj.get("LabelURL"):
                    lbl = str(p_obj["LabelURL"])
                    m_lbl = re.match(r"^(https?://[^/]+/data/[^/]+/[^/]+)/DATA/(?:[^/]+/)?(\d{7})/NAC/([^/]+)\.xml$", lbl, re.IGNORECASE)
                    if m_lbl:
                        b_url = f"{m_lbl.group(1)}/EXTRAS/BROWSE/{m_lbl.group(2)}/{m_lbl.group(3)}_pyr.tif"
                m_res = None
                try:
                    if p_obj.get("Map_resolution") is not None:
                        m_res = round(float(p_obj["Map_resolution"]), 3)
                except (TypeError, ValueError):
                    m_res = None
                return {
                    "product_name": p_obj.get("Product_name") or obs_clean,
                    "product_type": pt,
                    "external_url": p_obj.get("External_url"),
                    "label_url": p_obj.get("LabelURL"),
                    "browse_url": b_url,
                    "observation_time": p_obj.get("Observation_time") or p_obj.get("UTC_start_time"),
                    "center_lon_deg": round(c_lon_, 7),
                    "center_lat_deg": round(c_lat_, 7),
                    "bounds_lonlat_deg": [round(w_, 7), round(s_, 7), round(e_, 7), round(n_, 7)],
                    "footprint_polygon": poly_,
                    "map_resolution_m": m_res,
                }

            variants = [_parse_product(p_item) for p_item in prod_list]
            primary = variants[0]
            record = {
                "obs_id": obs_clean,
                **primary,
                "variants": variants,
                "source": f"NASA PDS ODE ({pt})",
            }
            cache_file.write_text(json.dumps(record, indent=2), encoding="utf-8")
            return record
        except Exception:
            continue

    return None


def fetch_lroc_solar_geometry(
    obs_id: str,
    external_url: str | None = None,
    cache_dir: Path = DEFAULT_PDS_CACHE_DIR,
) -> dict[str, Any] | None:
    """Retrieve and cache verified NASA/ASU LROC NAC solar incidence & azimuth metadata."""
    obs_clean = extract_lroc_observation_id(obs_id) or obs_id.upper()
    obs_base = re.sub(r"[LR][EC]$", "", obs_clean, flags=re.IGNORECASE)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{obs_base}.json"

    cached: dict[str, Any] = {}
    if cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8")) or {}
            sg = cached.get("solar_geometry")
            if (
                isinstance(sg, dict)
                and isinstance(sg.get("incidence_deg"), (int, float))
                and isinstance(sg.get("solar_azimuth_deg"), (int, float))
                and 0.0 < float(sg["incidence_deg"]) < 90.0
            ):
                return sg
        except Exception:
            cached = {}

    candidate_urls: list[str] = []
    if external_url:
        candidate_urls.append(external_url)
    if cached.get("external_url") and cached["external_url"] not in candidate_urls:
        candidate_urls.append(str(cached["external_url"]))
    if not candidate_urls:
        pds_rec = fetch_pds_lroc_observation(obs_base, cache_dir=cache_dir)
        if pds_rec:
            cached = dict(pds_rec)
            if pds_rec.get("external_url"):
                candidate_urls.append(str(pds_rec["external_url"]))
    for suffix in ("LC", "RC", "LE", "RE"):
        u = f"https://data.lroc.im-ldi.com/lroc/view_lroc/LRO-L-LROC-3-CDR-V1.0/{obs_base}{suffix}"
        if u not in candidate_urls:
            candidate_urls.append(u)

    def _extract_float(html: str, label: str) -> float | None:
        m = re.search(rf"{label}\s*</[^>]+>\s*<[^>]+>\s*([-+]?\d+(?:\.\d+)?)", html, re.IGNORECASE)
        if not m:
            return None
        try:
            return float(m.group(1))
        except ValueError:
            return None

    for url in candidate_urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "LUNARIS/3.1"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                html = resp.read().decode("utf-8", "ignore")
            inc = _extract_float(html, "Incidence angle")
            north_az = _extract_float(html, "North azimuth")
            sub_solar_az = _extract_float(html, "Sub solar azimuth")
            if inc is None or north_az is None or sub_solar_az is None:
                continue
            if not (0.0 < inc < 90.0):
                continue

            emission = _extract_float(html, "Emission angle")
            phase = _extract_float(html, "Phase angle")
            solar_az_cw_north = (north_az - sub_solar_az) % 360.0
            sg = {
                "obs_id": obs_base,
                "product_id": cached.get("product_name") or f"{obs_base}LC",
                "incidence_deg": round(inc, 4),
                "solar_elevation_deg": round(90.0 - inc, 4),
                "north_azimuth_ccw_deg": round(north_az, 4),
                "sub_solar_azimuth_ccw_deg": round(sub_solar_az, 4),
                "solar_azimuth_deg": round(solar_az_cw_north, 4),
                "emission_angle_deg": round(emission, 4) if emission is not None else None,
                "phase_angle_deg": round(phase, 4) if phase is not None else None,
                "observation_time": cached.get("observation_time"),
                "external_url": url,
                "source": "NASA/ASU LROC CDR Metadata",
            }
            if cached:
                cached["solar_geometry"] = sg
                try:
                    cache_file.write_text(json.dumps(cached, indent=2), encoding="utf-8")
                except Exception:
                    pass
            else:
                try:
                    cache_file.write_text(json.dumps({"obs_id": obs_base, "solar_geometry": sg}, indent=2), encoding="utf-8")
                except Exception:
                    pass
            return sg
        except Exception:
            continue

    return None


def _strip_corners_from_polygon(poly: list[list[float]]) -> tuple[list[float], list[float], list[float], list[float]]:
    """Return (NW, NE, SE, SW) corners from a 4-vertex strip polygon."""
    pts = poly[:4] if len(poly) >= 4 else poly
    sorted_lat = sorted(pts, key=lambda pt: pt[1], reverse=True)
    north_pair = sorted(sorted_lat[:2], key=lambda pt: pt[0])
    south_pair = sorted(sorted_lat[2:4], key=lambda pt: pt[0])
    nw, ne = north_pair[0], north_pair[1]
    sw, se = south_pair[0], south_pair[1]
    return nw, ne, se, sw


def _bilinear_uv_to_lonlat(
    u: float,
    v: float,
    nw: list[float],
    ne: list[float],
    se: list[float],
    sw: list[float],
) -> list[float]:
    lon = (
        (1.0 - u) * (1.0 - v) * nw[0]
        + u * (1.0 - v) * ne[0]
        + u * v * se[0]
        + (1.0 - u) * v * sw[0]
    )
    lat = (
        (1.0 - u) * (1.0 - v) * nw[1]
        + u * (1.0 - v) * ne[1]
        + u * v * se[1]
        + (1.0 - u) * v * sw[1]
    )
    return [round(float(lon), 7), round(float(lat), 7)]


def _match_against_single_browse(
    crop_gray: Any,
    variant: dict[str, Any],
    cache_dir: Path,
) -> dict[str, Any] | None:
    import math
    import cv2
    import numpy as np
    from PIL import Image

    browse_url = variant.get("browse_url")
    prod_name = str(variant.get("product_name") or "").split(".")[0].upper()
    if not browse_url or not prod_name:
        return None

    pyr_path = cache_dir / f"{prod_name}_pyr.tif"
    sift_cache = cache_dir / f"{prod_name}_f1t_sift.npz"

    if not pyr_path.is_file():
        try:
            req = urllib.request.Request(browse_url, headers={"User-Agent": "LUNARIS/3.1"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                pyr_path.write_bytes(resp.read())
        except Exception:
            return None

    try:
        if sift_cache.is_file():
            cached = np.load(sift_cache)
            pts_ref = cached["pts"]
            des_ref = cached["des"]
            W_r = int(cached["w_ref"])
            H_r = int(cached["h_ref"])
        else:
            Image.MAX_IMAGE_PIXELS = None
            with Image.open(pyr_path) as im:
                n_frames = getattr(im, "n_frames", 1)
                target_frame = 1 if n_frames > 1 else 0
                im.seek(target_frame)
                ref_gray = np.array(im.convert("L"))
            H_r, W_r = ref_gray.shape
            sift_ref = cv2.SIFT_create(nfeatures=1500)
            all_pts: list[tuple[float, float]] = []
            all_des: list[Any] = []
            chunk_h = 2048
            stride = 1792
            for y0 in range(0, H_r, stride):
                y1 = min(H_r, y0 + chunk_h)
                patch = ref_gray[y0:y1, :]
                kps, des = sift_ref.detectAndCompute(patch, None)
                if kps and des is not None:
                    for kp in kps:
                        all_pts.append((float(kp.pt[0]), float(kp.pt[1] + y0)))
                    all_des.append(des)
                if y1 >= H_r:
                    break
            if len(all_pts) < 20 or not all_des:
                return None
            pts_ref = np.float32(all_pts)
            des_ref = np.vstack(all_des)
            np.savez_compressed(sift_cache, pts=pts_ref, des=des_ref, w_ref=W_r, h_ref=H_r)

        sift_q = cv2.SIFT_create(nfeatures=3500)
        bf = cv2.BFMatcher(cv2.NORM_L2)
        best_match: tuple[int, int, Any, float, float] | None = None  # (n_inl, good_len, M, scale, rot_deg)
        for q_img in (crop_gray, cv2.flip(crop_gray, 1)):
            kp_q, des_q = sift_q.detectAndCompute(q_img, None)
            if not kp_q or des_q is None or len(kp_q) < 10:
                continue
            matches = bf.knnMatch(des_q, des_ref, k=2)
            good = [m for m, n in matches if m.distance < 0.79 * n.distance]
            if len(good) < 8:
                continue
            src = np.float32([kp_q[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
            dst = np.float32([pts_ref[m.trainIdx] for m in good]).reshape(-1, 1, 2)
            M_cand, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=5.5)
            if M_cand is None or inl is None:
                continue
            n_inl_cand = int(inl.sum())
            if n_inl_cand < 8:
                continue
            scale_cand = float(math.hypot(M_cand[0, 0], M_cand[1, 0]))
            if not (0.15 <= scale_cand <= 1.5):
                continue
            rot_cand = float(math.degrees(math.atan2(M_cand[1, 0], M_cand[0, 0])))
            if best_match is None or n_inl_cand > best_match[0]:
                best_match = (n_inl_cand, len(good), M_cand, scale_cand, rot_cand)
            if n_inl_cand >= 15:
                break

        if best_match is None:
            # Stage 2: Pyramidal normalized cross-correlation on frame 2 (handles smooth/low-keypoint regolith & all 4 flips)
            Image.MAX_IMAGE_PIXELS = None
            with Image.open(pyr_path) as im:
                n_frames = getattr(im, "n_frames", 1)
                f2_idx = 2 if n_frames > 2 else (1 if n_frames > 1 else 0)
                scale_f = 0.25 if f2_idx == 2 else (0.5 if f2_idx == 1 else 1.0)
                im.seek(f2_idx)
                ref_f2 = np.array(im.convert("L"))
            H_2, W_2 = ref_f2.shape
            h_c, w_c = crop_gray.shape
            tw = max(16, int(round(w_c * scale_f)))
            th = max(16, int(round(h_c * scale_f)))
            if tw >= W_2 or th >= H_2:
                return None

            best_ncc = 0.0
            best_loc = (0, 0)
            best_second = 0.0
            best_rot = 0.0
            for rot_deg_cand, q_img in (
                (0.0, crop_gray),
                (0.0, cv2.flip(crop_gray, 1)),
                (180.0, cv2.rotate(crop_gray, cv2.ROTATE_180)),
                (180.0, cv2.flip(crop_gray, 0)),
            ):
                tpl = cv2.resize(q_img, (tw, th), interpolation=cv2.INTER_AREA)
                res_map = cv2.matchTemplate(ref_f2, tpl, cv2.TM_CCOEFF_NORMED)
                _, mx, _, loc = cv2.minMaxLoc(res_map)
                if mx > best_ncc:
                    # Measure second-best peak outside a 150px exclusion window
                    masked = res_map.copy()
                    x_a = max(0, loc[0] - 75)
                    y_a = max(0, loc[1] - 75)
                    x_b = min(masked.shape[1], loc[0] + 75)
                    y_b = min(masked.shape[0], loc[1] + 75)
                    masked[y_a:y_b, x_a:x_b] = -1.0
                    _, sec_mx, _, _ = cv2.minMaxLoc(masked)
                    best_ncc = float(mx)
                    best_second = float(sec_mx)
                    best_loc = loc
                    best_rot = rot_deg_cand

            if best_ncc < 0.55 or (best_ncc < 0.70 and (best_ncc - best_second) < 0.10):
                return None

            x0, y0 = best_loc
            u_vals = [x0 / W_2, (x0 + tw) / W_2, (x0 + tw) / W_2, x0 / W_2]
            v_vals = [y0 / H_2, y0 / H_2, (y0 + th) / H_2, (y0 + th) / H_2]
            nw, ne, se, sw = _strip_corners_from_polygon(variant["footprint_polygon"])
            poly_ll = [
                _bilinear_uv_to_lonlat(min(max(u, 0.0), 1.0), min(max(v, 0.0), 1.0), nw, ne, se, sw)
                for u, v in zip(u_vals, v_vals)
            ]
            poly_ll.append(poly_ll[0])
            lons = [pt[0] for pt in poly_ll[:-1]]
            lats = [pt[1] for pt in poly_ll[:-1]]
            w_lon, e_lon = round(min(lons), 7), round(max(lons), 7)
            s_lat, n_lat = round(min(lats), 7), round(max(lats), 7)
            if e_lon <= w_lon or n_lat <= s_lat:
                return None
            return {
                "product_name": variant.get("product_name"),
                "inlier_count": int(round(best_ncc * 25)),
                "inlier_ratio": round(best_ncc, 4),
                "confidence": round(min(0.95, max(0.75, best_ncc)), 4),
                "estimated_orientation_deg": best_rot,
                "estimated_gsd_m_per_px": variant.get("map_resolution_m"),
                "bounds_lonlat_deg": [w_lon, s_lat, e_lon, n_lat],
                "footprint_polygon": poly_ll,
                "center_lon_deg": round((w_lon + e_lon) / 2.0, 7),
                "center_lat_deg": round((s_lat + n_lat) / 2.0, 7),
            }

        n_inl, good_len, M, _scale, rot_deg = best_match

        h_c, w_c = crop_gray.shape
        corners = np.float32([[0, 0], [w_c, 0], [w_c, h_c], [0, h_c]]).reshape(-1, 1, 2)
        mapped = cv2.transform(corners, M).reshape(-1, 2)
        u_vals = [float(x / W_r) for x, _ in mapped]
        v_vals = [float(y / H_r) for _, y in mapped]
        if min(u_vals) < -0.15 or max(u_vals) > 1.15 or min(v_vals) < -0.15 or max(v_vals) > 1.15:
            return None

        nw, ne, se, sw = _strip_corners_from_polygon(variant["footprint_polygon"])
        poly_ll = [
            _bilinear_uv_to_lonlat(min(max(u, 0.0), 1.0), min(max(v, 0.0), 1.0), nw, ne, se, sw)
            for u, v in zip(u_vals, v_vals)
        ]
        poly_ll.append(poly_ll[0])
        lons = [pt[0] for pt in poly_ll[:-1]]
        lats = [pt[1] for pt in poly_ll[:-1]]
        w_lon, e_lon = round(min(lons), 7), round(max(lons), 7)
        s_lat, n_lat = round(min(lats), 7), round(max(lats), 7)
        if e_lon <= w_lon or n_lat <= s_lat:
            return None

        c_lon = round((w_lon + e_lon) / 2.0, 7)
        c_lat = round((s_lat + n_lat) / 2.0, 7)
        inlier_ratio = round(n_inl / max(good_len, 1), 4)
        conf = round(min(0.97, 0.72 + 0.015 * min(n_inl, 16)), 4)

        return {
            "product_name": variant.get("product_name"),
            "inlier_count": n_inl,
            "inlier_ratio": inlier_ratio,
            "confidence": conf,
            "estimated_orientation_deg": round(rot_deg, 2),
            "estimated_gsd_m_per_px": variant.get("map_resolution_m"),
            "bounds_lonlat_deg": [w_lon, s_lat, e_lon, n_lat],
            "footprint_polygon": poly_ll,
            "center_lon_deg": c_lon,
            "center_lat_deg": c_lat,
        }
    except Exception:
        return None


def match_crop_in_pds_browse(
    image_path: Path,
    pds_record: dict[str, Any],
    cache_dir: Path = DEFAULT_PDS_CACHE_DIR,
) -> dict[str, Any] | None:
    """Match an uploaded crop against its parent LROC NAC LC/RC pyramidal browse TIFFs via SIFT+RANSAC."""
    import cv2

    crop_gray = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if crop_gray is None or crop_gray.size == 0:
        return None

    cache_dir.mkdir(parents=True, exist_ok=True)
    variants = pds_record.get("variants") or [pds_record]
    best: dict[str, Any] | None = None
    for variant in variants:
        res = _match_against_single_browse(crop_gray, variant, cache_dir)
        if res is not None and (best is None or res["inlier_count"] > best["inlier_count"]):
            best = res
    return best
