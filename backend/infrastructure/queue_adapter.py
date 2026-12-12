"""Configurable job queue adapters: Local Persistent Queue & optional Redis/RQ (Task 14)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable


class JobQueueBackend(ABC):
    """Queue abstraction accepting strictly serializable `(job_id,)` payloads only."""

    @property
    @abstractmethod
    def backend_name(self) -> str:
        """Identifier (`local` | `redis`)."""

    @abstractmethod
    def is_available(self) -> tuple[bool, str]:
        """Check whether this queue backend is ready to dispatch jobs."""

    @abstractmethod
    def enqueue(
        self,
        job_id: str,
        *,
        job_type: str,
        timeout_sec: int,
    ) -> str:
        """Dispatch serializable `job_id` for execution; return queue reference ID."""


class LocalPersistentQueueAdapter(JobQueueBackend):
    """Offline Windows-compatible queue dispatching serializable job IDs to Local Worker pool."""

    def __init__(self, dispatch_fn: Callable[[str], None]) -> None:
        self._dispatch_fn = dispatch_fn

    @property
    def backend_name(self) -> str:
        return "local"

    def is_available(self) -> tuple[bool, str]:
        return True, "Local persistent SQLite-backed worker pool ready (offline Windows compatible)."

    def enqueue(self, job_id: str, *, job_type: str, timeout_sec: int) -> str:
        self._dispatch_fn(job_id)
        return f"local:{job_id}"


class RedisRQQueueAdapter(JobQueueBackend):
    """Redis + RQ dispatch adapter (validates live Redis connectivity; Windows SimpleWorker compatible)."""

    def __init__(self, *, redis_url: str, queue_name: str = "lunaris_science") -> None:
        self._redis_url = redis_url
        self._queue_name = queue_name

    @property
    def backend_name(self) -> str:
        return "redis"

    def is_available(self) -> tuple[bool, str]:
        try:
            import redis
            client = redis.from_url(self._redis_url, socket_connect_timeout=0.5, socket_timeout=0.5)
            ok = bool(client.ping())
            return (ok, "Redis connected and RQ queue ready.") if ok else (False, "Redis ping returned False.")
        except Exception as exc:
            return (
                False,
                f"Redis server unreachable at configured URL ({type(exc).__name__}); "
                "use LINUX RQ worker / Docker Redis or queue_backend='local'.",
            )

    def enqueue(self, job_id: str, *, job_type: str, timeout_sec: int) -> str:
        import redis
        from rq import Queue

        conn = redis.from_url(self._redis_url)
        q = Queue(name=self._queue_name, connection=conn, default_timeout=timeout_sec)
        rq_job = q.enqueue(
            "backend.workers.tasks.execute_job_entrypoint",
            job_id,
            job_id=job_id,
            job_timeout=timeout_sec,
            description=f"LUNARIS {job_type} ({job_id})",
        )
        return f"rq:{rq_job.id}"
