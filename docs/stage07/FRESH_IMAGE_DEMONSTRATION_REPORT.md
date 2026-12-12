# Stage 07B — Fresh Real-Image End-to-End Application Demonstration (`Task 23`)

**Important Scientific Distinction:** The input below is a **fresh application demonstration input** (`Tier B` image-local crop, never previously uploaded or processed in Stage 03–06 Apollo 17 demos). Because its source crop (`shared_evaluation_v1/test`) was evaluated once by `EXP-C` during historical Stage 02B benchmarking, it is **explicitly labeled `APPLICATION_INPUT_ONLY_NOT_BLIND_UNSEEN_EVAL`** — never a blind independent held-out test (`docs/TECHNICAL_LOCK.md` §3).

---

## 1. Fresh Source Input Provenance

- **File:** `scientific_data/prepared/shared_evaluation_v1/test/images/000005_NAC_DTM_FRESH3_M143954642_60CM_0924_image.png`
- **SHA-256:** `2f7968bebe06101f7de7f877da9d6d0ea3669307c10edb0396b3924e72b164f2`
- **Dimensions / Scale:** `500 x 500 px`, `assumed_gsd_m_per_px = 0.60 m/px` (`300 x 300 m` image-local extent)
- **Ingest Classification:** `tier_b_nongeoreferenced`, `coordinate_system_mode = "image_local"`, `crs_id = null`, `has_dem = false`

---

## 2. Executed End-to-End Workflow (`verify_stage07_fresh_and_perf.py`)

Executed in isolated FastAPI `TestClient` against the live backend codebase (`task-5372`):

1. **Imagery Upload & Validation (`POST /v1/datasets/upload`):** Registered `ds_2f7968bebe06` in `307.06 ms` (`HTTP 201`).
2. **Metadata Check (`GET /v1/datasets/ds_2f7968bebe06/metadata`):** Confirmed `tier_b_nongeoreferenced`, `crs_id = null`, `500x500 px`, `0.60 m/px`.
3. **Model Selection (`GET /v1/models`):** Confirmed `lunaris-v3-exp-c-yolo26s-seg` active (`e01-yolo26s-seg-coco` and `e05-yolo11s-seg-comparator` blocked until RTX 5070 weights exist).
4. **Real CPU Inference (`POST /v1/analyses`, `quick_scan`, `scientific`, `reuse_cached_detections = false`):** Completed `an_9973c8508971` end-to-end in `27,624.32 ms` (including real `YOLO26s-seg` forward pass & Stage 03 pipeline).
5. **Polygon & Measurement Retrieval (`GET /v1/analyses/an_9973c8508971/boulders`):** Retrieved **`56` detected boulders** (`imagery_b0001`: `confidence_raw = 0.629772`, `equivalent_diameter_m = 5.3737 m`, `feret_max_m = 7.225 m`, `height_m = null`).
6. **Hazard & Layer Generation (`GET /layers`):** Produced all `19` layer descriptors cleanly with DEM/terrain gaps marked unavailable rather than fabricated.
7. **Threshold Recalculation (`POST /hazards/recalculate`, `boulder_only`, `1.5 m / 3.5 m`):** Executed in **`106.36 ms`**, advancing to `hazard_version = 2` with **`ai_inference_reexecuted = false`**.
8. **Mission Compatibility Assessment (`POST /missions/assess`):** Completed with strict abstention semantics intact (`require_g1_validated_detector = true`).
9. **Export & Integrity (`POST /exports` -> `GET /exports?download_zip=true`):**
   - Downloaded `43,598`-byte `LUNARIS_ANALYSIS.zip` (`zip_sha256: 2ea835451407a629db434b304c34883ea9e927687d5dad4a8f861a90176d7d17`, matching `X-Lunaris-Sha256` header).
   - Contains `15` members (cleanly excluding Apollo 17 PNG figures via the Stage 07A `tasks.py` fix); **`14 / 14` files in `LUNARIS_ANALYSIS/checksums.sha256` verified byte-for-byte with `0` mismatches**, including `6` `mission/*` artifacts.
