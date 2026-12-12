"""Baseline security controls: path safety, artifact IDs, auth policy & rate limiting (Task 18)."""
from __future__ import annotations

import hmac
import re
import time
import threading
from collections import defaultdict, deque
from pathlib import Path

from fastapi import HTTPException, Request, status

from backend.core.config import BackendSettings
from backend.core.logging import redact_secrets

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{1,127}$")


def validate_safe_identifier(value: str, *, label: str = "identifier") -> str:
    """Verify identifier contains no slashes, `..`, null bytes, or unsafe traversal tokens."""
    if not value or ".." in value or "/" in value or "\\" in value or not _SAFE_ID_RE.match(value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label}: contains disallowed path characters.",
        )
    return value


def resolve_safe_child_path(root: Path, relative_path: str) -> Path:
    """Resolve `relative_path` strictly inside `root`, rejecting any traversal outside `root`."""
    if not relative_path or "\x00" in relative_path:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed path.")
    base = root.resolve()
    target = (base / relative_path).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Path traversal blocked.") from exc
    return target


class InMemoryRateLimiter:
    """Lightweight sliding-window request throttle for baseline abuse protection."""

    def __init__(self, max_per_min: int = 300) -> None:
        self._max_per_min = max(1, int(max_per_min))
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, client_key: str) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            q = self._buckets[client_key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self._max_per_min:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded; retry shortly.",
                )
            q.append(now)


def resolve_caller_identity(
    request: Request,
    settings: BackendSettings,
    *,
    require_mutation_access: bool = False,
    membership_lookup: object | None = None,
) -> dict[str, object]:
    """Enforce baseline & Stage 04C auth policy without confusing client strings with verified identity."""
    from backend.auth.identity import resolve_identity_from_request

    return resolve_identity_from_request(
        request,
        settings,
        require_mutation_access=require_mutation_access,
        membership_lookup=membership_lookup,
    ).to_dict()


def sanitize_error_detail(message: object, settings: BackendSettings) -> str:
    """Redact secrets and internal host paths from public HTTP error messages."""
    txt = redact_secrets(str(message))
    if not settings.expose_internal_paths:
        txt = txt.replace(str(settings.repo_root), "<repo>")
        if settings.runtime_data_dir:
            txt = txt.replace(str(settings.runtime_data_dir), "<runtime>")
    return txt
