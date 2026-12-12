"""Supabase JWT verification & optional REST membership lookup (Task 04)."""
from __future__ import annotations

from typing import Any

import httpx
import jwt
from fastapi import HTTPException, status


class SupabaseJWTVerifier:
    """Verify Supabase-issued JWT Bearer tokens without trusting client-supplied user claims."""

    def __init__(
        self,
        *,
        jwt_secret: str | None = None,
        audience: str = "authenticated",
        issuer: str | None = None,
    ) -> None:
        self._jwt_secret = jwt_secret
        self._audience = audience
        self._issuer = issuer

    def verify_bearer_jwt(self, token: str) -> dict[str, Any]:
        if not self._jwt_secret:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase JWT verifier is not configured with LUNARIS_SUPABASE_JWT_SECRET.",
            )
        try:
            kwargs: dict[str, Any] = {
                "algorithms": ["HS256"],
                "audience": self._audience,
                "options": {"require": ["exp", "sub"]},
            }
            if self._issuer:
                kwargs["issuer"] = self._issuer
            claims = jwt.decode(token, self._jwt_secret, **kwargs)
            return dict(claims)
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Expired Supabase authentication token.",
            ) from exc
        except jwt.InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Supabase authentication token.",
            ) from exc


class SupabaseMembershipClient:
    """Optional PostgREST membership resolver when live Supabase credentials are configured."""

    def __init__(self, *, supabase_url: str | None, service_role_key: str | None) -> None:
        self._url = (supabase_url or "").rstrip("/")
        self._key = service_role_key

    @property
    def is_configured(self) -> bool:
        return bool(self._url and self._key)

    def fetch_project_memberships(self, user_id: str) -> dict[str, str]:
        """Return `{project_id: role}` via Supabase REST if configured; empty mapping offline."""
        if not self.is_configured:
            return {}
        resp = httpx.get(
            f"{self._url}/rest/v1/project_memberships",
            params={"user_id": f"eq.{user_id}", "select": "project_id,role"},
            headers={
                "apikey": str(self._key),
                "Authorization": f"Bearer {self._key}",
            },
            timeout=5.0,
        )
        resp.raise_for_status()
        rows = resp.json()
        return {str(r["project_id"]): str(r["role"]).upper() for r in rows if r.get("project_id")}
