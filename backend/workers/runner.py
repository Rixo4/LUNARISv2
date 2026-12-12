"""Local Worker Pool & RQ Worker management service (Tasks 13 & 14)."""
from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from backend.core.config import BackendSettings
from backend.core.logging import configure_logging
from backend.repositories.base import JobRepository
from backend.workers.tasks import execute_job_entrypoint

_LOGGER = configure_logging()


class ScientificWorkerService:
    """Manages local ThreadPool execution, startup crash recovery, and clean shutdown."""

    def __init__(
        self,
        *,
        settings: BackendSettings,
        job_repo: JobRepository,
    ) -> None:
        self._settings = settings
        self._job_repo = job_repo
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, int(settings.worker_concurrency)),
            thread_name_prefix="lunaris-worker",
        )
        self._futures: dict[str, Future[Any]] = {}
        self._shutting_down = False
        recovered = self._job_repo.mark_incomplete_running_failed_on_boot()
        if recovered > 0:
            _LOGGER.warning("Marked %d incomplete jobs as FAILED after restart.", recovered)

    @property
    def is_alive(self) -> bool:
        return not self._shutting_down

    def submit_local(self, job_id: str) -> None:
        """Dispatch `job_id` onto the bounded local scientific worker thread pool."""
        if self._shutting_down:
            raise RuntimeError("Worker service is shutting down.")
        fut = self._executor.submit(execute_job_entrypoint, job_id)
        self._futures[job_id] = fut

    def wait_for_job(self, job_id: str, timeout: float | None = None) -> Any:
        fut = self._futures.get(job_id)
        if fut is None:
            return None
        return fut.result(timeout=timeout)

    def shutdown(self, *, wait: bool = True) -> None:
        self._shutting_down = True
        self._executor.shutdown(wait=wait)
