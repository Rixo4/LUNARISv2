"""Centralized exception handlers & safe redacted ErrorEnvelope responses (Tasks 03 & 18)."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.core.config import BackendSettings
from backend.core.logging import configure_logging, correlation_id_var
from backend.core.security import sanitize_error_detail

_LOGGER = configure_logging()


def _envelope(
    *,
    status_code: int,
    error: str,
    detail: str,
    settings: BackendSettings,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": error,
            "detail": sanitize_error_detail(detail, settings),
            "status_code": status_code,
            "correlation_id": correlation_id_var.get("-"),
        },
    )


def register_exception_handlers(app: FastAPI, settings: BackendSettings) -> None:
    @app.exception_handler(HTTPException)
    async def _http_exc_handler(request: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict):
            err_code = str(exc.detail.get("code") or "HTTPException")
            detail_msg = str(exc.detail.get("message") or exc.detail.get("reason") or exc.detail)
        else:
            err_code = "HTTPException"
            detail_msg = str(exc.detail)
        return _envelope(
            status_code=exc.status_code,
            error=err_code,
            detail=detail_msg,
            settings=settings,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_exc_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _envelope(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error="ValidationError",
            detail=str(exc.errors()),
            settings=settings,
        )

    @app.exception_handler(ValueError)
    async def _value_exc_handler(request: Request, exc: ValueError) -> JSONResponse:
        return _envelope(
            status_code=status.HTTP_400_BAD_REQUEST,
            error="InvalidScientificInput",
            detail=str(exc),
            settings=settings,
        )

    @app.exception_handler(KeyError)
    async def _key_exc_handler(request: Request, exc: KeyError) -> JSONResponse:
        return _envelope(
            status_code=status.HTTP_404_NOT_FOUND,
            error="ResourceNotFound",
            detail=str(exc),
            settings=settings,
        )

    @app.exception_handler(Exception)
    async def _unhandled_exc_handler(request: Request, exc: Exception) -> JSONResponse:
        _LOGGER.exception("Unhandled backend error on %s", request.url.path)
        return _envelope(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error="InternalServerError",
            detail="An internal error occurred; inspect server logs with correlation_id.",
            settings=settings,
        )
