# Authentication & Authorization Architecture (`backend/auth/`)

- **Identity Resolver:** [identity.py](../../backend/auth/identity.py)
- **Supabase JWT Verifier:** [supabase.py](../../backend/auth/supabase.py)
- **RBAC & Resource Ownership:** [permissions.py](../../backend/auth/permissions.py)

---

## 1. Modes & Guarantees

| Auth Mode | Identity Source | Remote Unauth Allowed? | Untrusted Client User Headers |
| --- | --- | --- | --- |
| `local_demo` *(LOCAL_DEMO only)* | Loopback demo label (`local_demo:<hint>`) | **Blocked** on mutations; **Forbidden** in `CLOUD` / `production` | Rejected outside loopback |
| `token` | Constant-time `hmac.compare_digest` Bearer check | Only valid token | Ignored |
| `supabase` | Verified HS256 JWT (`exp`, `sub`, `aud`, optional `iss`) + server-side `project_memberships` | Valid JWT only | Client-supplied `user_id`/`reviewer_id` NEVER trusted over verified `sub` |

## 2. Role Hierarchy & Ownership Enforcement

- `VIEWER` (`1`): Read public demo & assigned-project datasets, analyses, layers, tiles, points, exports.
- `REVIEWER` (`2`): `VIEWER` + submit human verification reviews (`POST /reviews`).
- `RESEARCHER` (`3`): `REVIEWER` + upload imagery (`POST /datasets/upload`), launch analyses (`POST /analyses`), generate COGs (`POST /layers/{id}/cog`).
- `OWNER` (`4`): Full administrative control including historical revision restoration (`POST /revisions/{rev}/restore`).

Cross-project access tests in `test_c03_supabase_jwt_rbac_and_cloud_fail_closed` verify that an `OWNER` of `proj_beta` receives **`HTTP 403 Forbidden`** when attempting to read a private dataset belonging to `proj_alpha`.
