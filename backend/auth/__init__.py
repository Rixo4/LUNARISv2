"""Stage 04C Authentication, Supabase JWT & RBAC Ownership package (`backend.auth`)."""
from __future__ import annotations

from backend.auth.identity import CallerIdentity, resolve_identity_from_request
from backend.auth.permissions import (
    ROLE_RANK,
    LunarisRole,
    authorize_project_resource,
    require_minimum_role,
)
from backend.auth.supabase import SupabaseJWTVerifier, SupabaseMembershipClient

__all__ = [
    "CallerIdentity",
    "LunarisRole",
    "ROLE_RANK",
    "SupabaseJWTVerifier",
    "SupabaseMembershipClient",
    "authorize_project_resource",
    "require_minimum_role",
    "resolve_identity_from_request",
]
