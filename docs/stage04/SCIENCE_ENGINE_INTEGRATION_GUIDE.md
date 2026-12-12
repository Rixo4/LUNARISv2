# LUNARIS V3.1 — Stage 04 Science Engine Integration Guide

## 1. Python Invocation Pattern
```python
from science.integration import AnalysisRequest, CancellationToken, LunarisScienceEngine

engine = LunarisScienceEngine()
session = engine.analyze_region(
    AnalysisRequest(
        source_imagery_path="...",
        dem_path="...",
        coverage_path="...",
        inference_profile="regional_scan",
        mode="scientific",
    ),
    progress_callback=lambda st: job_store.update(st.analysis_id, st.to_dict()),
    cancel_token=token,
)
manifest = engine.get_manifest(session.analysis_id)
dashboard = engine.get_evidence_dashboard(session.analysis_id)
```

## 2. Dynamic Recalculation, Review Revisions & Export
- **Threshold slider update:** Call `engine.recalculate_hazards(analysis_id, new_hazard_config)` — never touches YOLO weights.
- **Mission profile switch:** Call `engine.assess_mission_compatibility(analysis_id, mission_req)`.
- **Human verification edit:** Call `engine.apply_review_revision(analysis_id, actions, reviewer_id=..., summary_reason=...)` — invalidates dependent caches and preserves immutable baseline AI predictions.
- **Bundle export:** Call `engine.export_analysis(analysis_id, export_root=job_dir, create_zip=True)` to emit `LUNARIS_ANALYSIS.zip` with `checksums.sha256`.

## 3. Dependency Graph & Checkpoint Substitution Rules
- Pass `checkpoint_path` explicitly on `AnalysisRequest` when testing future `E01`/`E05` weights; `LunarisScienceEngine` hashes the weight file and blocks reusing `EXP-C` cached detections, OOF calibration curves, or `DetectabilityRegistry` metrics automatically.
- Ensure Stage 04 environment includes `pydantic>=2.7` and `fastapi` without removing `.venv-ml` / `.venv-geo` isolation.
