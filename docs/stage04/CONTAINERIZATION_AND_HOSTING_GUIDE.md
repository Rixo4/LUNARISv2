# LUNARIS V3.1 — Stage 04F Containerization & Cloud Hosting Blueprint

Directory: [`deploy/docker/`](file:///C:/FILES/LUNARIS/deploy/docker)

> [!IMPORTANT]
> Docker Engine, `psql` client, and `redis-server` are **not installed on the current Windows development host**. Container builds (`Dockerfile.api`, `Dockerfile.worker`, `docker-compose.yml`), live PostgreSQL/PostGIS connections, live Supabase cloud auth, and live Cloudflare R2 uploads remain **unverified against live external cloud/container infrastructure** until executed on a Linux/cloud host with credentials configured.

## Container Blueprints Included
- `deploy/docker/Dockerfile.api`: Python 3.11 + `libgdal-dev`/GDAL runtime, non-root `lunaris` user, `/health` Docker `HEALTHCHECK`, launches `uvicorn backend.main:app`.
- `deploy/docker/Dockerfile.worker`: Python 3.11 scientific worker image launching `rq.cli worker` pointed at `$LUNARIS_REDIS_URL`.
- `deploy/docker/docker-compose.yml`: Reference topology (`postgis/postgis:16-3.4`, `redis:7-alpine`, `api`, `worker`) configured for `LUNARIS_DEPLOYMENT_PROFILE=CLOUD`.
- `deploy/docker/.dockerignore`: Excludes `.venv*`, `.git`, `.env*`, large archives, and local `backend/runtime_data/`.

## Profile Isolation Rules (`backend/core/config.py`)
1. `LOCAL_DEMO` works offline on `127.0.0.1` with zero external accounts or internet access.
2. `CLOUD` (`or environment=production` / non-loopback host) **fails closed at startup** (`ValueError`) if `auth_mode=local_demo`, if `postgres` lacks `LUNARIS_DATABASE_URL`, or if `r2` lacks `LUNARIS_R2_*` credentials.

