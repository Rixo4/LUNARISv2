# LUNARIS V3 | Technical Design Lock

**STARFORGE · SW-1 Lunar Boulder Hazard Mapper · Team CYBERPUNK**  
**Revision:** 3.0 · **Date:** 2026-12-01  
**Status:** Architecture and scope locked for development; experimental parameters and release acceptance remain evidence-gated. Supersedes previous V1/V2 recommendations where inconsistent.

## 1. Mission and scope

LUNARIS is a ground-based lunar mapping and pre-mission decision-support workstation. It converts high-resolution orbital imagery into georeferenced boulder instances, physical measurements, adjustable hazard and uncertainty layers, terrain visualizations, spacecraft-specific candidate landing poses, conditional touchdown exposure estimates and rover routes.

It is not an onboard guidance system, a flight-certified landing safety tool or a guarantee of mission success. Missing observations and hazards below the detectable scale must never be presented as safe. No invented measurements, labels, model results or elevation data.

### Mandatory SW-1 outcomes (official problem statements, p. 8)

1. Train a boulder detector and evaluate it on unseen imagery.
2. Estimate individual boulder positions and sizes; convert pixels to metres with image scale.
3. Build a hazard map from boulder size and density, using adjustable thresholds.
4. Show the analysis and confidence for each detection in an interactive viewer.

### Feature contract (original LUNARIS nine-slide PPT, slides 3–8)

| ID | Locked capability | Delivery gate |
|---|---|---|
| Base | Trained instance segmentation, physical sizing, density, hazard classes, globe | P0 |
| F01 | Ranked landing-site recommendations and explicit abstention | P1 |
| F02 | Configurable spacecraft body, feet, clearance, mission limits | P1 |
| F03 | Coverage, resolution, visibility and uncertainty layers | P0/P1 |
| F04 | Combine mapped rocks and available crater, slope and roughness evidence | P2 |
| F05 | Deterministic evidence-based ranking explanations | P1 |
| F06 | Shadow-aware detection, visibility masks and validation strata | P1 |
| F07 | Rover routes with inflated obstacles, slope constraints and unknown-terrain policy | P2 |
| F08 | Local DEM-derived 3D terrain, linked to global globe | P2 |
| F09 | Compare mission scenarios without repeating image inference | P1 |
| F10 | Human add, remove, edit and confirm; version changes and recompute affected results | P1 |
| F11 | Conditional touchdown hazard/unknown exposure with uncertainty | P1 |
| F12 | Calibrated stereo reconstruction with NASA ASP/ISIS | P3 |
| F13 | Search and optimize position/orientation of actual footprint | P1 |
| F14 | Register multiple illumination observations and fuse only usable evidence | P3 |

P0 is mandatory; P1 provides the flagship differentiation; P2 expands mission operations; P3 is contingent on suitable data and compute. Every feature remains in scope; unsupported data-dependent operations must report unavailable rather than simulate measurements.

## 2. Research and data lock

| Dataset / product | Role | Status at review |
|---|---|---|
| BOULDERING 2024 processed, Zenodo 14250874 | Primary supervised training, segmentation polygons, source IDs | Listed open; 4,976 images across Moon/Mars/Earth; 601.4 MB archive. Lunar count and labels not audited. |
| BOULDERING 2024 raw, Zenodo 14250970 | Recover geographic mapping, native scale, fully annotated tile extents, reference polygons | Listed open; 16.4 GB; 64 lunar/Martian images and 3 Earth images. Cold-spot labels partly model-generated. |
| BoulderNet research archive, Zenodo 8171052 | Published Mask R-CNN weights/configuration and scientific baseline | Listed open; may overlap 2024 data; never treat overlapping regions as independent test data. |
| NASA LROC PDS RDR | Scientific map-projected imagery, reference scales, metadata | Primary mapping source; prefer orthorectified products. |
| LROC NAC_DTM_APOLLO17_2M | Integrated primary demo: Taurus-Littrow | Catalogue lists 0.60 m/px orthomosaic, 2 m DTM, confidence and slope products. Crop after checking data/registration. |
| Aitken Mare / Menelaus | Secondary boulder-rich demo candidates | Use only if map-projected scale and location available; otherwise illustrative only. |
| Global lunar boulder density, Zenodo 15520275 | Regional context and external aggregate comparison | Listed available; predictions/aggregates, not independent truth. |
| Individual global boulders, Zenodo 15521245 | Potential future context | Embargoed until 2027-04-01 according to listing; not a dependency. |
| Harmonized 46-region boulder database, Zenodo 22054032 | Candidate external size-distribution checks and references | 2026 listing; inspect archive, provenance, overlap and licensing before any use. |
| Circumpolar boulder inventory, Zenodo 23232738 | Candidate polar aggregate/context data | 2026 listing; inspect coverage and minimum mapped size; not independent labels by default. |

Data audit precedes model training. Download the processed archive, verify the published MD5 `9bca6f6ab69a5090b7b5081189191703`, safely extract, and create immutable dataset manifests. Do not deserialize untrusted pickle metadata. Record source image ID, body, region group, tile bounds, GSD, native resolution, illumination, annotation provenance, label-completeness mask, checksums and license/attribution. Count lunar tiles and instances; verify masks visually, find invalid polygons and duplicate/overlapping locations; exclude unlabeled areas from negative samples. Acquire raw subsets as needed for sizing and independent assessment. Use explicit dataset versions and approved licenses.

Split by geographic region and overlapping source footprints, BEFORE tiling or augmentation. Group repeated observations of the same ground together. Target 70/15/15 by groups if possible; report actual counts. Keep calibration/model selection on training/validation only, hold test regions untouched. Where group counts are small, use group cross-validation for development plus an independent test region. Independently annotate complete test areas and negatives (craters, tracks, shadow edges). Review ambiguous examples and record annotator disagreement. Exclude pseudo-label-only tiles from evaluation. Apollo 17 is a demo, not automatically a held-out test; check training overlap.

## 3. AI perception contract

- Primary candidate: **YOLO26s-seg**; established comparator: YOLO11s-seg; research comparator: BoulderNet Mask R-CNN if reproducible. Train our own weights. Freeze the winner only after validation. No claim of superior lunar accuracy from generic benchmarks.
- Experiment A: lunar-only fine-tuning. Experiment B: planetary training followed by lunar-only fine-tuning. Use the same independent regions and comparable budgets; compare. Do not introduce Mars/Earth examples into lunar test metrics.
- Start with 512 and 1024 native-pixel tiles, 25% overlap, model input sizes matched where feasible. Select scale on validation. Upsizing a tile never creates spatial detail. Test multi-scale fusion/extra offset passes only if they improve recall, sizing and runtime trade-offs.
- Starter training configuration (not final): pretrained weights, one boulder class, seed 42, maximum 100 epochs, early stopping 20, automatic GPU-appropriate batch size, mixed precision where supported, framework optimizer defaults initially. Controlled rotations/flips, brightness/contrast and sensor noise. Transform illumination metadata with geometric augmentation if used. Avoid unrealistic distortion or synthetic labels as test truth.
- Inference: process native-resolution source windows; track offsets, resizing and padding; map masks back to original pixels; stitch boundary instances and deduplicate via spatially indexed mask/box overlap and edge-aware rules. Do not merge neighboring distinct boulders merely because they are close. Validate stitching on crowded and boundary cases.
- Measure maximum Feret diameter and equivalent diameter from visible projected outline. For isotropic orthorectified GSD `g`, projected area `A = pixel_area * g^2`, equivalent diameter `D = 2 sqrt(A/pi)`; otherwise transform geometry to a local metric frame before measuring. Do not infer height, buried extent or volume. Store error bounds where supported, not guessed values.
- Raw model confidence is a model score, not guaranteed detection probability. Fit optional Platt/isotonic calibration on validation matched predictions, evaluate reliability with explicit matching and localization criteria; report raw score if calibration evidence is insufficient.
- Record recall and measurement error by native pixel diameter, GSD, incidence/shadow, density and region. Establish detectable size bands only where reviewed validation supports them (goal: high recall with adequate sample counts). If mission-critical sizes lie below measured detectability, flag the limitation and abstain from full landing suitability recommendations. Use a conservative provisional five-pixel screening band for development only, not a proven minimum.

### Model selection and release gates

Predeclare acceptable operational precision and recall with validation data/compute constraints before model selection. Aim initially for >=90% recall for resolvable mission-critical boulders at an operating point with >=70% precision; these are engineering targets, not results or universal safety requirements. Report region-level bootstrap intervals and sample counts. Compare mask AP50, AP50:95, box AP for challenge reporting, precision, recall, diameter MAE/bias, calibration and runtime. Choose highest hazard-critical recall subject to precision and latency budget, then measurement accuracy; tune thresholds on validation. Report failures and reduce the advertised operating domain if targets are not reached. Use untouched test data once for final assessment; a subsequent model revision needs a new reserved evaluation or clearly labeled exploratory results. Save configs, environment lockfiles, metrics, split manifest, checksums and model card.

## 4. Lunar geometry and ingest contract

Use Moon 2015 spherical geographic reference (`IAU_2015:30100`, radius 1,737,400 m), planetocentric latitude and east-positive longitude; API longitude [-180,180). Preserve source WKT2, reference frame and original longitude conventions. Normalize and test coordinate order, poles and antimeridian. Use a region-centered metric azimuthal equidistant projection for compact regional calculations, or suitable polar projection with distortion checks. Record each region's CRS definition. Use an appropriate area-preserving calculation if distortion is significant. Never use WGS84 geography or default Web Mercator for lunar scientific distances. RFC 7946 GeoJSON is Earth WGS84: use explicit `LunarFeatureCollection` schema with `body`, `crs_wkt`, coordinate order and units, or private GeoJSON-like payload explicitly labeled non-RFC7946. Convert to Cesium positions with lunar ellipsoid. Store PostGIS geometry in verified lunar/custom SRIDs (or local SRID 0 geometry isolated by region plus WKT); never compare different frames without transformation.

Ingest tiers:
- A: map-projected GeoTIFF/PDS RDR with valid scale and lunar CRS, preferred; validate actual coverage against selected AOI.
- B: ordinary PNG/JPEG with independently supplied pixel scale and accurate spatial transform/control points; otherwise image-local detection only. A center/radius alone is not georeferencing.
- C: raw camera EDR / calibrated stereo: separate ISIS/SPICE processing workflow. Unsupported raw products are rejected with actionable guidance until implemented.

Keep original scientific data immutable. Validate raster dimensions, format, finite metadata, nodata and extent; clip only after projection; register repeated sources with independent tie-point residuals; retain masks and provenance per observation. Do inference per native observation before fusing detections rather than blending different illumination into a destructive mosaic. Generate a visual mosaic separately. Convert scientific rasters to COGs; preserve native resolution and nodata. Never assume a fine rasterized grid makes DEM data more accurate. Use nearest-neighbor/mode for categorical products.

## 5. Hazard and uncertainty contract

Maintain independent evidence layers: valid coverage, GSD, detectability, shadows, detection masks, max diameter, count density, rock area fraction, clearance, DEM/slope/roughness, crater features (when sourced), registration/DEM confidence and mission-specific classes. Store quality/reason flags separately from hazard severity.

Density = count of accepted boulder centroids in a documented moving window / valid observed area; display per 100 m² or km². Also calculate union area of mapped polygons / observed area to avoid double-counting. Require sufficient valid window coverage; preserve nodata. Initial 10 m x 10 m window; configurable. Start with 1 m display/analysis grid only if justified by source scale and tested error. Use metric vector geometry for final footprint clearance. Derive slope from registered DEM in metric units, retain native resolution and analysis baseline; unavailable or coarse relief is not a zero-slope measurement.

Four user-facing classes: low mapped hazard (official safe category, qualified), caution, high mapped hazard (unsafe category), unknown. A known high hazard stays visible even if other data are missing. Unknown flags remain separately available in all classes. In the absence of a known high hazard, insufficient coverage, mission-critical detectability or required terrain evidence prevents a low-hazard label. Boulder-only results must explicitly state missing terrain factors. No weighted average may hide a hard exclusion.

Illustrative demo defaults from earlier blueprint: maximum diameter low <2 m, caution 2–4 m, high >4 m; density low <2, caution 2–5, high >5 per 100 m²; slope low <5°, caution 5–10°, high >10°. All are editable simulation thresholds, NOT NASA or vehicle standards. Low classification must be gated by the actual detectable-size band; a coarse source may make the 2 m threshold unusable. Version thresholds and use size uncertainty near cutoffs. Human verification creates a revision, never overwrites raw model predictions; invalidate and recompute derived artifacts.

## 6. Landing and risk contract

Model a candidate pose `(x_m, y_m, theta_deg)` with configurable body envelope and landing-foot polygons, clearance buffers, maximum slope (when available), acceptable mapped exposure and unknown exposure, and a position/orientation error model. V1 uses conservative 2D horizontal exclusion geometry; it cannot verify physical clearance under the body, boulder height, leg-level topography or dynamics. Profiles: generic micro/standard/heavy presets, widths 2/4/8 m, nominal margins 0.5/1/2 m, illustrative horizontal sigma 1/2/4 m. All values explicitly fictional, customizable and versioned. Do not claim actual spacecraft specifications.

1. Generate obstacle/unknown raster masks and Euclidean distance transform; use these for coarse candidate generation only (do not reject valid non-circular poses solely from an overconservative circumscribed radius).
2. Coarse 1 m candidate grid and 15° orientation search as starter settings; refine promising locations/angles. Verify exact final geometry with Shapely/STRtree, including buffered uncertainty and observation boundary intersections. Validate raster-screening against exact geometry.
3. Apply hard constraints to nominal footprints and user-selected risk/unknown limits. If mission-required evidence is absent, return insufficient evidence, or clearly limited boulder-only candidates where permitted.
4. Simulate shared touchdown offsets across candidates with a seeded configurable bivariate Gaussian (independent standard deviation 2 m starter, optional covariance/orientation error). A scenario distribution is an assumption, not an empirically established lander error model. Optional advanced scrambled Sobol runs use powers of two (1024 screening, 8192 finalist) and independent scrambles to estimate numerical variability. Default ordinary Monte Carlo: 1000 screening, 10000 final; report binomial Wilson interval for IID samples only. Reuse identical offsets for comparisons. Do not use IID intervals for Sobol samples.
5. For each simulation record H = intersects mapped forbidden geometry, U = touches unknown/outside coverage. Both can occur. Report P(H), P(U), P(H or U), clearance quantiles and sample count. These are conditional on the mapped evidence and error model, not physical mission-failure probabilities. If zero observed hits, still report the uncertainty interval. Extend boundary and position error models only after calibration, otherwise show sensitivity scenarios.
6. Compare feasible candidates with a Pareto frontier across low exposure, low unknown exposure, clearance, terrain and coverage. Initial rank is lexicographic: lower combined exposure, then lower mapped exposure, then higher clearance; use a documented tolerance for practically equivalent values, then terrain where available and stable ID. No arbitrary universal weighted score. Allow alternative trade-off views and return at most five spatially distinct alternatives initially. Do not compare full-terrain and boulder-only results as if equivalent.
7. Generate reason codes from calculated metrics: nearest obstacle, nominal clearance, hazard/unknown exposure, required data unavailable, rejected constraints. Report no candidate if none is feasible. Cache evidence independently from mission parameters.

## 7. Terrain, multi-illumination and rover

- Local terrain first: use matched Apollo 17 DTM and confidence. Compute slope and roughness at explicit baseline; do not derive boulder heights from low-resolution elevation. Global Cesium Moon is context; it cannot resolve individual landing hazards. Render native-resolution regional terrain in a linked local 3D mesh or properly georeferenced tiles; validate vertical reference and height offset. No fabricated relief.
- Stereo extension: NASA Ames Stereo Pipeline stable release with ISIS, SPICE kernels and calibrated observations from different orbits. Left/right labels in one NAC observation are not automatically a useful stereo pair. Check viewing geometry, illumination, overlap and error; report completeness and RMSE against independent available terrain reference. Implement as separate optional Linux worker, not a blocker for core detection.
- Multi-illumination: align repeat observations, flag shadows per image and track resolution/registration. Fuse detections only from usable evidence; retain source provenance and review conflicts. A missing detection in shadow is not proof a rock disappeared. No image-generation in scientific layers.
- Rover: A* on metric cost grid with rover-width plus clearance obstacle inflation, blocked unknown by default, slope/roughness constraints where supported, no corner-cutting; check all route segments against obstacles. Optimize distance plus explicit nonnegative risk/terrain costs with an admissible heuristic for standard A*. Report route length, exposure, clearance and unavailable factors. Add Theta* or D* Lite only after measured need; a candidate path does not guarantee rover traversability.

## 8. Product and infrastructure lock

**Frontend:** Next.js App Router, TypeScript, Tailwind CSS, shadcn/ui, CesiumJS, Zustand (UI/mission state), TanStack Query (API cache), Plotly.js or Recharts (select one initially; use Recharts for simple charts), Motion for purposeful animation. Desktop-first, dark aerospace UI with readable typography, accessible labels and color-independent hazard legend. Cesium client-only component with Moon ellipsoid and no Earth imagery defaults. Use Discovery mode on a blank Moon; Exploration mode uses contextual global lunar imagery. Both share one analysis and coordinates. Regional 2D/3D inspection, boulder selection/edit, layers, thresholds, mission configuration, rank/risk comparison, rover and validation views. Do not build ten separate dashboards before one coherent workflow. Provide explicit observed coverage, progress/error state and cached demo mode labeled as such.

**Backend:** Python 3.11 starting environment, FastAPI/Pydantic, PyTorch/Ultralytics, OpenCV, NumPy/SciPy, GDAL/Rasterio/PyProj/Shapely. Modular monolith + Redis/RQ worker; isolate optional GPU and stereo workers. Pin exact dependency versions in lockfiles after compatibility smoke tests. Local Docker Compose is the mandatory reproducible deployment. Cloud: Vercel frontend, Docker-capable CPU backend (Railway as first candidate, GPU worker if necessary), Supabase PostgreSQL/PostGIS/Auth. Use S3-compatible object storage (Cloudflare R2 first choice) for large imagery/weights; Supabase free Storage per-file cap is 50 MB, so don't rely on it for orbital originals. Signed direct multipart uploads with checksums and expiry; never proxy huge rasters through frontend serverless functions. Confirm actual plan limits/cost, Cesium access and data attribution before cloud deployment. Maintain local demo assets and a blank-globe fallback independent of online basemap.

**License decision:** use AGPL-compatible open-source release path for Ultralytics unless team obtains appropriate alternative licensing; verify all dataset, model-weight and dependency licenses before redistribution. If closed-source is required, resolve licensing before deployment or use a suitable differently licensed model. Do not treat provider marketing as legal advice.

**Data contracts:** regions and CRS definitions; source observations and quality/provenance; jobs; model versions; detections and immutable revisions; hazard layer artifacts and thresholds; lander/rover profiles; landing candidates; simulation results; routes; mission scenarios; validation runs. PostGIS stores vectors, metadata and indexes; object store stores COGs, tile pyramids, original data, weights, reports and exported geometry. Version artifacts by source hashes, model version, config and detection revision. Separate mission cache keys from inference cache keys. Publish geographic imagery tiles and region vectors with explicit lunar coordinates and nodata. Large data/weights outside Git. API contracts via OpenAPI.

API V1: `POST /v1/regions`, `POST /v1/uploads/sign`, `POST /v1/regions/{id}/analyses` (202/job), `GET /v1/jobs/{id}`, `GET /v1/analyses/{id}`, `GET /v1/analyses/{id}/boulders`, `PATCH /v1/boulders/{id}` (revision-aware), `POST /v1/analyses/{id}/hazards`, `POST /v1/analyses/{id}/landing`, `POST /v1/analyses/{id}/rover`, `GET /v1/artifacts/{id}`. Long jobs queued with bounded retries, progress and cancellation; idempotent outputs, authorization, upload size/pixel quotas, sandbox raster processing, secure secrets, no arbitrary source URL fetch, and logs without secrets. Explicit artifact states: pending/running/succeeded/failed/canceled/unsupported.

Repository:

```
lunaris/
  frontend/
  backend/{api,core,schemas,services,workers}/
  ml/{datasets,training,evaluation,configs}/
  scientific_data/{manifests,metadata,sample_regions}/
  infrastructure/{docker,migrations}/
  tests/{unit,integration,e2e,scientific}/
  docs/{TECHNICAL_LOCK.md,model_card.md,data_card.md,decisions/}
  docker-compose.yml
  .env.example
  README.md
```

## 9. Acceptance tests and implementation gates

| Gate | Evidence required to pass |
|---|---|
| G0 data | Download/checksum, audited lunar subset/counts, reviewed labels and provenance, leakage-free grouped split; confirmed demo AOI and CRS. |
| G1 perception | Train and compare actual models; report unseen metrics by size/lighting; inspect negatives and tile boundaries; produce versioned weights and model card. |
| G2 mapping | Known-scale synthetic geometry gives correct size/area; real reviewed annotations yield measured errors; roundtrip coordinate and control-point registration tests; density/threshold changes and nodata behave correctly. |
| G3 end-to-end | Upload valid cropped region, run worker, reveal patch on both globe modes, inspect confidence, change hazard thresholds, edit a boulder, observe correct invalidation; invalid georeferencing rejected or limited to image-local mode. |
| G4 landing | Synthetic obstacle/unknown fixtures with exact known intersections; no nominal violations; shared seeded simulation; confidence intervals; mission settings change rankings without inference; insufficient-evidence state tested. |
| G5 comparative science | Fixed-threshold and footprint-center baselines versus mission-adaptive geometry at identical held-out reviewed terrain and touchdown offsets. Report hazardous exposure, unknown exposure, retained area, false-low-hazard rate and clearance; avoid rewarding rejection of all sites. |
| G6 advanced | DEM alignment and slope tests; stereo validation if supported; rover segment collision and blocked unknown tests; multi-illumination alignment and coverage audit. |
| G7 demo | Reproducible Docker run, pinned environment, security checks, measured CPU/GPU and memory/runtime on actual demo hardware, offline cached real results with provenance, live workflow on a fresh small region. |

Initial performance goals (not measured): smooth desktop globe interaction, <2 seconds for cached region/layer switching and <5 seconds for small cached hazard recalculation where hardware allows. Measure p50/p95 and record dataset and hardware. No fixed full-image processing promise without benchmarks. The initial demo AOI is 500 x 500 m cropped from registered data, with larger-scale tests after core validation.

Build order: G0 → G1/G2 (frontend globe scaffold can run in parallel) → G3 → G4/G5 → G6 → G7. First demo: real unseen crop → actual masks and metre measurements → adjustable hazards + unknown → switch globe modes → compare generic lander profiles → visualize touchdown offsets → show reasons and validation. Local DEM, rover and advanced features only presented as operational when validated.

## 10. Locked versus evidence-gated decisions

Locked: mission scope, all 14 features, instance-segmentation approach, lunar-aware scientific data model, primary dataset candidate and fallback, model benchmark protocol, modular stack, deterministic evidence fusion, exact footprint analysis, conditional risk simulation, dual globe UX, prioritization and scientific safeguards. Changes require a short architecture decision record with evidence and consequences.

Evidence-gated: exact lunar image count and split, usable demo AOI, final model weights/version and threshold, tile size and augmentation, detectable size, physical uncertainty, slope limits, mission-specific thresholds, real lander error assumptions, final runtime, dependency versions and hosting budget. These are not unresolved design drift; they are measurable implementation decisions. No invented accuracy or claims of an experimentally optimal architecture.

## 11. Source register (reviewed 2026-12-01)

- Project sources: `StarForge Problem Statements.pdf`, p.8; `LUNARIS_STARFORGE1_pptx.pptx`, slides 1–9. These establish challenge requirements and the proposed feature/architecture baseline.
- BOULDERING processed: https://zenodo.org/records/14250874
- BOULDERING raw: https://zenodo.org/records/14250970
- BoulderNet baseline: https://zenodo.org/records/8171052 ; https://doi.org/10.1029/2023JE008013
- BOULDERING implementation: https://github.com/astroNils/YOLOv8-BeyondEarth
- Global lunar boulder research: https://doi.org/10.1029/2025JE008981 ; https://zenodo.org/records/15520275 ; https://zenodo.org/records/15521245
- Additional 2026 candidate references: https://zenodo.org/records/22054032 ; https://zenodo.org/records/23232738
- Apollo 17 product and LROC data: https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO17_2M ; https://pds.nasa.gov/ds-view/pds/viewProfile.jsp?dsid=LRO-L-LROC-5-RDR-V1.0
- YOLO26 and YOLO11: https://docs.ultralytics.com/models/yolo26 ; https://docs.ultralytics.com/models/yolo11
- Detector calibration: https://arxiv.org/abs/2405.20459
- Lunar CRS and GeoJSON: https://psdi.astrogeology.usgs.gov/moon/standards/data_examples/ ; https://www.rfc-editor.org/info/rfc7946/
- Cesium Moon: https://cesium.com/platform/cesium-ion/content/cesium-moon/ ; https://sandcastle.cesium.com/?id=moon
- NASA stereo: https://stereopipeline.readthedocs.io/en/stable/examples/lronac.html
- NASA SPLICE hazard detection: https://www.nasa.gov/safe-and-precise-landing-integrated-capabilities-evolution-splice/
- NASA Moon Trek (existing analysis and rock detection capabilities): https://trek.nasa.gov/moon/
- Sobol: https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.qmc.Sobol.html
- GDAL COG: https://gdal.org/en/stable/drivers/raster/cog.html
- Storage/deployment: https://supabase.com/docs/guides/storage/uploads/file-limits ; https://developers.cloudflare.com/r2/objects/upload-objects/ ; https://vercel.com/docs/errors/function_payload_too_large

**Research boundary:** Public listings, documentation and available research descriptions were reviewed. Archives were not downloaded or audited, models were not trained, and algorithms were not run against real lunar data during this design review. Several full pages returned access/cache errors; listing details are not byte-level verification. The source register includes candidate sources, not assertions that every dataset is compatible or licensed for every use. Existing project code and deployment remain unverified. All proposed engineering defaults are explicitly provisional where experimental validation is necessary.
