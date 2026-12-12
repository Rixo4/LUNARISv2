"""Role-Based Access Control (Owner, Researcher, Reviewer, Viewer) & Project Ownership Guards (Task 04)."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import HTTPException, status

LunarisRole = Literal["OWNER", "RESEARCHER", "REVIEWER", "VIEWER"]

ROLE_RANK: dict[str, int] = {
    "VIEWER": 1,
    "REVIEWER": 2,
    "RESEARCHER": 3,
    "OWNER": 4,
}


def require_minimum_role(actor: dict[str, Any], minimum_role: LunarisRole, *, action: str = "operation") -> None:
    """Verify actor holds at least `minimum_role` cleanly."""
    role = str(actor.get("role") or "VIEWER").upper()
    if ROLE_RANK.get(role, 0) < ROLE_RANK[minimum_role]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{role}' lacks permission for {action} (requires >= {minimum_role}).",
        )


def authorize_project_resource(
    actor: dict[str, Any],
    *,
    resource_project_id: str | None,
    resource_owner_id: str | None = None,
    minimum_role: LunarisRole = "VIEWER",
    is_public_demo: bool = False,
) -> None:
    """Enforce project membership & cross-project isolation in multi-tenant/Supabase mode."""
    auth_mode = str(actor.get("auth_mode") or "local_demo")
    if auth_mode in ("local_demo", "token"):
        require_minimum_role(actor, minimum_role, action=f"access project {resource_project_id or 'default'}")
        return

    # Supabase / multi-tenant strict ownership & membership check
    actor_id = str(actor.get("actor_id") or "")
    project_roles = dict(actor.get("project_roles") or {})
    if is_public_demo and minimum_role == "VIEWER":
        return

    if resource_owner_id and actor_id == resource_owner_id:
        return

    if not resource_project_id or resource_project_id not in project_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-project or unowned resource access denied.",
        )

    eff_role = str(project_roles[resource_project_id]).upper()
    if ROLE_RANK.get(eff_role, 0) < ROLE_RANK[minimum_role]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Project role '{eff_role}' insufficient for operation (requires >= {minimum_role}).",
        )
