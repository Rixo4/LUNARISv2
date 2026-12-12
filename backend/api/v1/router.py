"""Aggregated API v1 router registration (Task 03)."""
from __future__ import annotations

from fastapi import APIRouter, FastAPI

from backend.api.v1 import (
    analyses,
    artifacts,
    boulders,
    datasets,
    hazards,
    health,
    jobs,
    localization,
    missions,
    models,
    reviews,
    visualization,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(models.router)
api_router.include_router(datasets.router)
api_router.include_router(analyses.router)
api_router.include_router(boulders.router)
api_router.include_router(hazards.router)
api_router.include_router(missions.profiles_router)
api_router.include_router(missions.router)
api_router.include_router(reviews.router)
api_router.include_router(artifacts.router)
api_router.include_router(visualization.router)
api_router.include_router(jobs.router)
api_router.include_router(localization.router)


def register_routers(app: FastAPI) -> None:
    """Attach all root health and `/v1/*` routes to the FastAPI application."""
    app.include_router(api_router)
