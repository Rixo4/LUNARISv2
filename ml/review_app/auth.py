"""Lightweight server-validated reviewer session management (stdlib only)."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ReviewerAuthManager:
    """Manages server-validated reviewer accounts and session tokens."""

    def __init__(self, review_dir: Path, require_auth: bool = True) -> None:
        self.review_dir = review_dir
        self.require_auth = require_auth
        self.accounts_path = review_dir / "reviewers.json"
        self.sessions: dict[str, dict[str, Any]] = {}

    def _load_accounts(self) -> dict[str, dict[str, str]]:
        if not self.accounts_path.is_file():
            return {}
        data = json.loads(self.accounts_path.read_text(encoding="utf-8"))
        return data.get("accounts", {})

    @staticmethod
    def hash_passcode(passcode: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac("sha256", passcode.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()

    def register_account(self, reviewer_id: str, passcode: str, role: str = "reviewer") -> None:
        rid = reviewer_id.strip()
        if not rid or not passcode:
            raise ValueError("reviewer_id and passcode are required.")
        salt = secrets.token_hex(16)
        p_hash = self.hash_passcode(passcode, salt)
        data = {"accounts": self._load_accounts()}
        data["accounts"][rid] = {"salt": salt, "passcode_hash": p_hash, "role": role}
        self.accounts_path.parent.mkdir(parents=True, exist_ok=True)
        self.accounts_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def login(self, reviewer_id: str, passcode: str) -> dict[str, Any]:
        rid = reviewer_id.strip()
        accounts = self._load_accounts()
        acct = accounts.get(rid)
        if not acct:
            raise ValueError(f"Unknown reviewer account: {rid}")
        expected = acct["passcode_hash"]
        actual = self.hash_passcode(passcode, acct["salt"])
        if not hmac.compare_digest(expected, actual):
            raise ValueError("Invalid reviewer passcode.")
        token = secrets.token_urlsafe(24)
        session = {
            "token": token,
            "reviewer_id": rid,
            "role": acct.get("role", "reviewer"),
            "issued_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        self.sessions[token] = session
        return session

    def logout(self, token: str) -> None:
        self.sessions.pop(token, None)

    def resolve_reviewer(self, token: str | None, client_reviewer_id: str = "") -> tuple[str, str]:
        """Return (verified_reviewer_id, auth_mode). Rejects unauthenticated requests when require_auth=True."""
        if token and token in self.sessions:
            sess = self.sessions[token]
            verified_id = sess["reviewer_id"]
            if client_reviewer_id.strip() and client_reviewer_id.strip() != verified_id:
                raise ValueError(
                    f"Session identity mismatch: session belongs to '{verified_id}', "
                    f"not '{client_reviewer_id.strip()}'."
                )
            return verified_id, "authenticated_session"
        if self.require_auth:
            raise ValueError("Authenticated reviewer session required; unauthenticated reviewer_id rejected.")
        rid = client_reviewer_id.strip()
        if not rid:
            raise ValueError("reviewer_id is required; never fabricate reviewer identity.")
        return rid, "unauthenticated_legacy"


def main() -> None:
    """Provision a reviewer account using hidden passcode input (getpass)."""
    import argparse
    import getpass

    parser = argparse.ArgumentParser(description="Provision a LUNARIS reviewer account.")
    parser.add_argument("--reviewer-id", required=True, help="Reviewer username/ID")
    parser.add_argument("--role", default="reviewer", choices=["reviewer", "lead_reviewer"])
    parser.add_argument(
        "--review-dir",
        type=Path,
        default=Path("scientific_data/manifests/review"),
        help="Review manifest directory containing reviewers.json",
    )
    args = parser.parse_args()

    pass1 = getpass.getpass(f"Enter passcode for '{args.reviewer_id}': ")
    pass2 = getpass.getpass("Confirm passcode: ")
    if pass1 != pass2:
        raise SystemExit("Passcodes do not match.")
    mgr = ReviewerAuthManager(args.review_dir, require_auth=True)
    mgr.register_account(args.reviewer_id, pass1, role=args.role)
    print(f"Provisioned reviewer account '{args.reviewer_id}' in {mgr.accounts_path}")


if __name__ == "__main__":
    main()
