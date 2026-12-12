"""Job orchestration, idempotency, cancellation & SSE event streaming service (Tasks 13-15, 17)."""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, AsyncIterator

from fastapi import HTTPException, status

from backend.core.config import BackendSettings
from backend.infrastructure.queue_adapter import JobQueueBackend
from backend.repositories.base import JobRepository


class JobService:
    """Manages durable job submission, duplicate-job protection, polling & SSE."""

    def __init__(
        self,
        *,
        settings: BackendSettings,
        job_repo: JobRepository,
        queue_adapter: JobQueueBackend,
        metrics: Any | None = None,
    ) -> None:
        self._settings = settings
        self._repo = job_repo
        self._queue = queue_adapter
        self._metrics = metrics

    def enqueue_job(
        self,
        *,
        analysis_id: str,
        job_type: str,
        payload: dict[str, Any],
        allow_duplicate_active: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        """Create persistent job record & dispatch serializable `(job_id,)` cleanly."""
        if not allow_duplicate_active:
            active = self._repo.find_active_for_analysis(analysis_id, job_type)
            if active is not None:
                return active, True

        total_active = self._repo.count_active_jobs()
        if total_active >= self._settings.max_pending_jobs:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Pending queue limit reached ({total_active}/{self._settings.max_pending_jobs} active jobs); "
                    "retry after existing jobs finish."
                ),
            )
        if job_type == "ANALYZE_REGION":
            active_an = self._repo.count_active_jobs("ANALYZE_REGION")
            if active_an >= self._settings.max_concurrent_analyses:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=(
                        f"Concurrent analysis workload limit reached ({active_an}/{self._settings.max_concurrent_analyses}); "
                        "retry shortly."
                    ),
                )

        ok_q, reason = self._queue.is_available()
        if not ok_q:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Configured job queue backend '{self._queue.backend_name}' unavailable: {reason}",
            )

        job_id = f"job_{uuid.uuid4().hex[:14]}"
        rec = {
            "job_id": job_id,
            "analysis_id": analysis_id,
            "job_type": job_type,
            "queue_backend": self._queue.backend_name,
            "status": "PENDING",
            "phase": "VALIDATING_INPUT",
            "progress_fraction": 0.0,
            "payload": payload,
            "max_retries": self._settings.job_max_retries,
            "initial_message": f"Accepted {job_type} on {self._queue.backend_name} queue.",
        }
        self._repo.create(rec)
        if self._metrics is not None:
            self._metrics.inc("jobs_enqueued_total")
        self._queue.enqueue(job_id, job_type=job_type, timeout_sec=self._settings.job_timeout_sec)
        created = self._repo.get(job_id)
        assert created is not None
        return created, False

    def get_job(self, job_id: str) -> dict[str, Any]:
        job = self._repo.get(job_id)
        if job is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown job_id: {job_id}")
        return job

    def list_events(self, job_id: str, *, after_seq: int = 0) -> list[dict[str, Any]]:
        self.get_job(job_id)
        return self._repo.list_events(job_id, after_seq=after_seq)

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        job = self.get_job(job_id)
        if job["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
            return {
                "job_id": job_id,
                "analysis_id": job["analysis_id"],
                "status": job["status"],
                "cancel_requested": job["cancel_requested"],
                "message": f"Job already terminal ({job['status']}).",
            }
        updated = self._repo.request_cancel(job_id)
        assert updated is not None
        return {
            "job_id": job_id,
            "analysis_id": updated["analysis_id"],
            "status": updated["status"],
            "cancel_requested": updated["cancel_requested"],
            "message": "Cancellation signal recorded for worker.",
        }

    async def stream_sse_events(self, job_id: str, *, last_seq: int = 0, poll_interval_sec: float = 0.25) -> AsyncIterator[str]:
        """Yield Server-Sent Events cleanly across reconnects until a terminal job state."""
        self.get_job(job_id)
        cursor = last_seq
        while True:
            events = self._repo.list_events(job_id, after_seq=cursor)
            for ev in events:
                cursor = int(ev["seq"])
                yield f"id: {cursor}\nevent: job_progress\ndata: {json.dumps(ev)}\n\n"
            job = self._repo.get(job_id)
            if job is None or job["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                if job is not None:
                    yield f"event: job_terminal\ndata: {json.dumps({'job_id': job_id, 'status': job['status'], 'phase': job['phase'], 'error': job.get('error')})}\n\n"
                break
            await asyncio.sleep(poll_interval_sec)
