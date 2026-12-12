"""Root, health, cached multi-subsystem readiness & protected ops metrics (Stage 04E)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from backend.api.dependencies import AppContainer, get_container, require_read_access
from backend.auth.permissions import require_minimum_role
from backend.schemas.common import HealthResponse, ReadinessResponse, RootInfoResponse, SubsystemReadiness

router = APIRouter(tags=["Health & Readiness"])


@router.get("/", response_model=RootInfoResponse)
def root_info(container: AppContainer = Depends(get_container)) -> RootInfoResponse:
    s = container.settings
    return RootInfoResponse(
        service=s.app_name,
        version=s.app_version,
        stage="04E+04F",
        environment=s.environment,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        scientific_release_approved=False,
    )


@router.get("/health", response_model=HealthResponse)
def health_check(container: AppContainer = Depends(get_container)) -> HealthResponse:
    s = container.settings
    return HealthResponse(
        status="ok",
        service=s.app_name,
        version=s.app_version,
        stage="04E+04F",
        g1_detector_passed=False,
        g2_scientific_release_passed=False,
    )


@router.get("/ready", response_model=ReadinessResponse)
def readiness_check(
    refresh: bool = Query(default=False, description="Force synchronous re-probe of external dependencies"),
    container: AppContainer = Depends(get_container),
) -> ReadinessResponse:
    s = container.settings
    db_ok = container.db.ping()
    st_ok = container.storage.ping()
    worker_ok = (container.worker_service is not None and container.worker_service.is_alive) or (s.queue_backend == "redis")

    snap, cache_meta = container.readiness_service.get_probe_snapshot(force_refresh=refresh)

    models = container.model_service.list_models()
    exp_c = next((m for m in models if m["model_id"] == "lunaris-v3-exp-c-yolo26s-seg"), None)
    model_ok = bool(exp_c and exp_c["checkpoint_available"])
    model_detail = (
        f"Fallback EXP-C available ({exp_c['checkpoint_sha256'][:12]}...); G1 pending."
        if model_ok and exp_c and exp_c.get("checkpoint_sha256")
        else "Fallback EXP-C weights missing."
    )

    datasets = container.dataset_service.list_datasets()
    data_ok = any(d["dataset_id"] == "apollo17" for d in datasets)
    data_detail = f"{len(datasets)} dataset(s) registered (Apollo 17={'ready' if data_ok else 'missing'})."

    overall_ready = bool(db_ok and st_ok and worker_ok and snap.geo_ok and model_ok and data_ok)
    return ReadinessResponse(
        ready=overall_ready,
        api_service=SubsystemReadiness(available=True, detail="FastAPI transport active."),
        science_worker=SubsystemReadiness(
            available=worker_ok,
            detail=f"queue_backend={s.queue_backend}, active_jobs={container.job_repo.count_active_jobs()}",
        ),
        geo_bridge=SubsystemReadiness(available=snap.geo_ok, detail=snap.geo_detail),
        model_artifacts=SubsystemReadiness(available=model_ok, detail=model_detail),
        scientific_data=SubsystemReadiness(available=data_ok, detail=data_detail),
        persistence_and_storage=SubsystemReadiness(
            available=bool(db_ok and st_ok),
            detail=f"{s.database_backend}={db_ok}, {s.storage_backend}={st_ok}",
        ),
        optional_redis_queue=SubsystemReadiness(available=snap.redis_ok, detail=snap.redis_detail),
        g1_detector_passed=False,
        g2_scientific_release_passed=False,
        readiness_cache=cache_meta,
    )


@router.get("/v1/ops/metrics")
def get_ops_metrics(
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    """Protected operational telemetry endpoint (OWNER only; never exposes secrets or host paths)."""
    require_minimum_role(actor, "OWNER", action="read_ops_metrics")
    return container.metrics.snapshot(
        extra={
            "queue_active_jobs": container.job_repo.count_active_jobs(),
            "queue_active_analyses": container.job_repo.count_active_jobs("ANALYZE_REGION"),
            "model_lifecycle": container.model_lifecycle.status_summary(),
            "config_limits": {
                "max_upload_bytes": container.settings.max_upload_bytes,
                "max_decoded_pixels": container.settings.max_decoded_pixels,
                "max_raster_dimension_px": container.settings.max_raster_dimension_px,
                "max_pending_jobs": container.settings.max_pending_jobs,
                "max_concurrent_analyses": container.settings.max_concurrent_analyses,
                "max_export_bytes": container.settings.max_export_bytes,
            },
        }
    )
