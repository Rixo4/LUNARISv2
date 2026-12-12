"""FastAPI dependency injection container & caller security resolvers (Tasks 03 & 18)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request, status

from backend.auth.permissions import LunarisRole, authorize_project_resource, require_minimum_role
from backend.core.config import BackendSettings
from backend.core.observability import BackendMetricsCollector
from backend.core.security import InMemoryRateLimiter, resolve_caller_identity
from backend.database import PostgresDatabase, apply_postgres_migrations, apply_sqlite_migrations
from backend.infrastructure import (
    ArtifactStorageBackend,
    JobQueueBackend,
    LocalArtifactStorage,
    LocalPersistentQueueAdapter,
    RedisRQQueueAdapter,
    SQLiteDatabase,
)
from backend.repositories import (
    AnalysisRepository,
    ArtifactRepository,
    BoulderSpatialRepository,
    DatasetRepository,
    HazardVersionRepository,
    JobRepository,
    MissionResultRepository,
    ModelRepository,
    PostgresAnalysisRepository,
    PostgresArtifactRepository,
    PostgresBoulderSpatialRepository,
    PostgresDatasetRepository,
    PostgresHazardVersionRepository,
    PostgresJobRepository,
    PostgresMissionResultRepository,
    PostgresModelRepository,
    PostgresProjectRepository,
    PostgresRevisionRepository,
    ProjectRepository,
    RevisionRepository,
    SQLiteAnalysisRepository,
    SQLiteArtifactRepository,
    SQLiteBoulderSpatialRepository,
    SQLiteDatasetRepository,
    SQLiteHazardVersionRepository,
    SQLiteJobRepository,
    SQLiteMissionResultRepository,
    SQLiteModelRepository,
    SQLiteProjectRepository,
    SQLiteRevisionRepository,
)
from backend.services import (
    AnalysisService,
    ArtifactService,
    DatasetService,
    JobService,
    MissionService,
    ModelLifecycleManager,
    ModelRegistryService,
    ReadinessCacheService,
    ScienceCoordinatorService,
    VisualizationService,
)
from backend.storage import ArtifactLifecycleManager, CloudflareR2Storage
from backend.workers import ScientificWorkerService, register_worker_context


@dataclass
class AppContainer:
    """Wires repository, storage, queue, science engine & services cleanly."""

    settings: BackendSettings
    db: Any
    storage: ArtifactStorageBackend
    lifecycle_manager: ArtifactLifecycleManager
    queue_adapter: JobQueueBackend
    worker_service: ScientificWorkerService | None
    rate_limiter: InMemoryRateLimiter
    metrics: BackendMetricsCollector
    readiness_service: ReadinessCacheService
    model_lifecycle: ModelLifecycleManager
    project_repo: ProjectRepository
    dataset_repo: DatasetRepository
    model_repo: ModelRepository
    analysis_repo: AnalysisRepository
    revision_repo: RevisionRepository
    hazard_repo: HazardVersionRepository
    job_repo: JobRepository
    artifact_repo: ArtifactRepository
    boulder_spatial_repo: BoulderSpatialRepository
    mission_repo: MissionResultRepository
    model_service: ModelRegistryService
    dataset_service: DatasetService
    artifact_service: ArtifactService
    science_service: ScienceCoordinatorService
    job_service: JobService
    analysis_service: AnalysisService
    visualization_service: VisualizationService
    mission_service: MissionService

    def shutdown(self) -> None:
        if self.worker_service is not None:
            self.worker_service.shutdown(wait=True)
        self.db.close()


def build_app_container(
    settings: BackendSettings | None = None,
    *,
    start_worker: bool = True,
) -> AppContainer:
    cfg = settings or BackendSettings()

    if cfg.storage_backend == "r2":
        assert cfg.r2_endpoint_url and cfg.r2_access_key_id and cfg.r2_secret_access_key and cfg.r2_bucket
        storage: ArtifactStorageBackend = CloudflareR2Storage(
            endpoint_url=cfg.r2_endpoint_url,
            access_key_id=cfg.r2_access_key_id,
            secret_access_key=cfg.r2_secret_access_key,
            bucket=cfg.r2_bucket,
            region=cfg.r2_region,
            presign_ttl_sec=cfg.r2_presign_ttl_sec,
            local_cache_dir=cfg.runtime_data_dir,
        )
    else:
        assert cfg.artifact_storage_dir is not None
        storage = LocalArtifactStorage(cfg.artifact_storage_dir)
    lifecycle = ArtifactLifecycleManager(storage)
    rate_limiter = InMemoryRateLimiter(max_per_min=cfg.rate_limit_requests_per_min)

    if cfg.database_backend == "postgres":
        assert cfg.database_url
        db: Any = PostgresDatabase(cfg.database_url)
        apply_postgres_migrations(db)
        project_repo: ProjectRepository = PostgresProjectRepository(db)
        dataset_repo: DatasetRepository = PostgresDatasetRepository(db)
        model_repo: ModelRepository = PostgresModelRepository(db)
        analysis_repo: AnalysisRepository = PostgresAnalysisRepository(db)
        revision_repo: RevisionRepository = PostgresRevisionRepository(db)
        hazard_repo: HazardVersionRepository = PostgresHazardVersionRepository(db)
        job_repo: JobRepository = PostgresJobRepository(db)
        artifact_repo: ArtifactRepository = PostgresArtifactRepository(db)
        boulder_spatial_repo: BoulderSpatialRepository = PostgresBoulderSpatialRepository(db)
        mission_repo: MissionResultRepository = PostgresMissionResultRepository(db)
    else:
        assert cfg.sqlite_db_path is not None
        db = SQLiteDatabase(cfg.sqlite_db_path)
        apply_sqlite_migrations(db)
        project_repo = SQLiteProjectRepository(db)
        dataset_repo = SQLiteDatasetRepository(db)
        model_repo = SQLiteModelRepository(db)
        analysis_repo = SQLiteAnalysisRepository(db)
        revision_repo = SQLiteRevisionRepository(db)
        hazard_repo = SQLiteHazardVersionRepository(db)
        job_repo = SQLiteJobRepository(db)
        artifact_repo = SQLiteArtifactRepository(db)
        boulder_spatial_repo = SQLiteBoulderSpatialRepository(db)
        mission_repo = SQLiteMissionResultRepository(db)

    model_svc = ModelRegistryService(settings=cfg, model_repo=model_repo)
    metrics_collector = BackendMetricsCollector()
    readiness_svc = ReadinessCacheService(settings=cfg)
    model_lifecycle = ModelLifecycleManager(settings=cfg)
    dataset_svc = DatasetService(settings=cfg, dataset_repo=dataset_repo, storage=storage)
    artifact_svc = ArtifactService(settings=cfg, artifact_repo=artifact_repo, storage=storage)
    science_svc = ScienceCoordinatorService(
        settings=cfg,
        analysis_repo=analysis_repo,
        revision_repo=revision_repo,
        hazard_repo=hazard_repo,
        dataset_service=dataset_svc,
        model_service=model_svc,
        artifact_service=artifact_svc,
        storage=storage,
        boulder_spatial_repo=boulder_spatial_repo,
        metrics=metrics_collector,
    )

    worker_svc: ScientificWorkerService | None = None
    if start_worker:
        worker_svc = ScientificWorkerService(settings=cfg, job_repo=job_repo)

    if cfg.queue_backend == "redis":
        queue_adapter: JobQueueBackend = RedisRQQueueAdapter(
            redis_url=cfg.redis_url,
            queue_name=cfg.redis_queue_name,
        )
    else:
        assert worker_svc is not None, "Local queue backend requires start_worker=True."
        queue_adapter = LocalPersistentQueueAdapter(worker_svc.submit_local)

    job_svc = JobService(settings=cfg, job_repo=job_repo, queue_adapter=queue_adapter, metrics=metrics_collector)
    analysis_svc = AnalysisService(
        settings=cfg,
        analysis_repo=analysis_repo,
        revision_repo=revision_repo,
        hazard_repo=hazard_repo,
        dataset_service=dataset_svc,
        model_service=model_svc,
        science_service=science_svc,
        job_service=job_svc,
        artifact_service=artifact_svc,
    )
    vis_svc = VisualizationService(
        settings=cfg,
        science_service=science_svc,
        analysis_service=analysis_svc,
        artifact_service=artifact_svc,
        storage=storage,
    )
    mission_svc = MissionService(
        analysis_repo=analysis_repo,
        mission_repo=mission_repo,
        science_service=science_svc,
        job_service=job_svc,
        artifact_service=artifact_svc,
    )

    container = AppContainer(
        settings=cfg,
        db=db,
        storage=storage,
        lifecycle_manager=lifecycle,
        queue_adapter=queue_adapter,
        worker_service=worker_svc,
        rate_limiter=rate_limiter,
        metrics=metrics_collector,
        readiness_service=readiness_svc,
        model_lifecycle=model_lifecycle,
        project_repo=project_repo,
        dataset_repo=dataset_repo,
        model_repo=model_repo,
        analysis_repo=analysis_repo,
        revision_repo=revision_repo,
        hazard_repo=hazard_repo,
        job_repo=job_repo,
        artifact_repo=artifact_repo,
        boulder_spatial_repo=boulder_spatial_repo,
        mission_repo=mission_repo,
        model_service=model_svc,
        dataset_service=dataset_svc,
        artifact_service=artifact_svc,
        science_service=science_svc,
        job_service=job_svc,
        analysis_service=analysis_svc,
        visualization_service=vis_svc,
        mission_service=mission_svc,
    )
    register_worker_context(container)
    return container


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def require_read_access(request: Request) -> dict[str, Any]:
    container = get_container(request)
    client_host = request.client.host if request.client else "unknown"
    container.rate_limiter.check(client_host)
    return resolve_caller_identity(
        request,
        container.settings,
        require_mutation_access=False,
        membership_lookup=container.project_repo.get_user_memberships,
    )


def require_mutation_access(request: Request) -> dict[str, Any]:
    container = get_container(request)
    client_host = request.client.host if request.client else "unknown"
    container.rate_limiter.check(client_host)
    return resolve_caller_identity(
        request,
        container.settings,
        require_mutation_access=True,
        membership_lookup=container.project_repo.get_user_memberships,
    )


def authorize_dataset_access(
    dataset_id: str,
    actor: dict[str, Any],
    container: AppContainer,
    *,
    minimum_role: LunarisRole = "VIEWER",
) -> dict[str, Any]:
    """Verify object-level project/ownership authorization for a dataset cleanly."""
    raw = container.dataset_repo.get(dataset_id)
    if raw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown dataset_id: {dataset_id}")
    authorize_project_resource(
        actor,
        resource_project_id=raw.get("project_id"),
        resource_owner_id=raw.get("owner_user_id"),
        minimum_role=minimum_role,
        is_public_demo=(dataset_id == "apollo17"),
    )
    return raw


def authorize_analysis_access(
    analysis_id: str,
    actor: dict[str, Any],
    container: AppContainer,
    *,
    minimum_role: LunarisRole = "VIEWER",
) -> dict[str, Any]:
    """Verify object-level project/ownership authorization for an analysis cleanly."""
    raw = container.analysis_repo.get(analysis_id)
    if raw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown analysis_id: {analysis_id}")
    authorize_project_resource(
        actor,
        resource_project_id=raw.get("project_id"),
        resource_owner_id=raw.get("owner_user_id"),
        minimum_role=minimum_role,
        is_public_demo=bool(raw.get("is_demonstration", False)),
    )
    return raw


def authorize_job_access(
    job_id: str,
    actor: dict[str, Any],
    container: AppContainer,
    *,
    minimum_role: LunarisRole = "VIEWER",
) -> dict[str, Any]:
    """Verify object-level authorization for a job via its parent analysis cleanly."""
    job = container.job_repo.get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown job_id: {job_id}")
    authorize_analysis_access(job["analysis_id"], actor, container, minimum_role=minimum_role)
    return job


def resolve_upload_project_scope(
    actor: dict[str, Any],
    requested_project_id: str | None = None,
    *,
    minimum_role: LunarisRole = "RESEARCHER",
) -> tuple[str, str]:
    """Resolve authenticated `(project_id, owner_user_id)` without trusting spoofs."""
    require_minimum_role(actor, minimum_role, action="create project resource")
    owner_id = str(actor.get("actor_id") or "local_demo")
    auth_mode = str(actor.get("auth_mode") or "local_demo")
    if auth_mode in ("local_demo", "token"):
        return requested_project_id or "proj_local_demo", owner_id

    project_roles = dict(actor.get("project_roles") or {})
    if requested_project_id:
        authorize_project_resource(
            actor,
            resource_project_id=requested_project_id,
            resource_owner_id=None,
            minimum_role=minimum_role,
            is_public_demo=False,
        )
        return requested_project_id, owner_id

    from backend.auth.permissions import ROLE_RANK

    for pid, role_name in project_roles.items():
        if ROLE_RANK.get(str(role_name).upper(), 0) >= ROLE_RANK[minimum_role]:
            return pid, owner_id
    return f"proj_user_{owner_id.replace(':', '_')[:24]}", owner_id
