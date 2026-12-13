"""LUNARIS V3.1 Stage 04A+04B FastAPI Application Factory & Entrypoint (Task 03)."""
from __future__ import annotations

from contextlib import asynccontextmanager
import re
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.api.dependencies import build_app_container
from backend.api.errors import register_exception_handlers
from backend.api.v1.router import register_routers
from backend.core.config import BackendSettings
from backend.core.logging import configure_logging, correlation_id_var

_CORRELATION_ID_RE = re.compile(r"^[A-Za-z0-9._\-]{1,64}$")


def create_app(
    settings: BackendSettings | None = None,
    *,
    start_worker: bool = True,
) -> FastAPI:
    """Build and configure the FastAPI LUNARIS CORE application without side effects until lifespan."""
    cfg = settings or BackendSettings()
    logger = configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("Starting LUNARIS CORE backend (%s)", cfg.redacted_summary())
        container = build_app_container(cfg, start_worker=start_worker)
        app.state.container = container
        container.readiness_service.warm_up_async()
        import threading

        def _warm_domain_gate() -> None:
            try:
                from science.geospatial.lunar_domain_gate import _get_clip_bundle

                _get_clip_bundle()
            except Exception:
                pass

        threading.Thread(target=_warm_domain_gate, daemon=True, name="lunaris-clip-warmup").start()
        try:
            yield
        finally:
            logger.info("Shutting down LUNARIS CORE backend cleanly.")
            container.shutdown()

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "LUNARIS V3.1 Finals Edition — Stage 04A+04B (LUNARIS CORE) Scientific API.\n\n"
            "Wraps the verified Stage 03G `LunarisScienceEngine` for lunar boulder mapping, "
            "dynamic hazard recalculation, mission compatibility, human verification revisions, "
            "and scientific artifact/layer exports. NOTE: Stage 02 G1 and Stage 03 G2 scientific "
            "approval gates remain NOT_PASSED; fallback detector is EXP-C."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Correlation-ID", "X-Lunaris-Sha256", "Accept-Ranges", "Content-Range"],
    )

    @application.middleware("http")
    async def correlation_and_security_middleware(request: Request, call_next):
        incoming_cid = (request.headers.get("X-Correlation-ID") or "").strip()
        cid = incoming_cid if _CORRELATION_ID_RE.match(incoming_cid) else uuid.uuid4().hex[:16]
        token = correlation_id_var.set(cid)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            correlation_id_var.reset(token)

        container = getattr(request.app.state, "container", None)
        if container is not None and cfg.metrics_enabled:
            container.metrics.record_http_request(
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=elapsed_ms,
            )

        response.headers["X-Correlation-ID"] = cid
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        logger.info(
            "http_request method=%s path=%s status=%d elapsed_ms=%.2f cid=%s",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
            cid,
        )
        return response

    register_exception_handlers(application, cfg)
    register_routers(application)
    return application


app = create_app()
