-- LUNARIS V3.1 Stage 06A/06B/06C Mission Result Persistence (PostgreSQL)

CREATE TABLE IF NOT EXISTS mission_results (
    result_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES analyses(analysis_id) ON DELETE CASCADE,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    owner_user_id TEXT NOT NULL,
    mission_kind TEXT NOT NULL CHECK (mission_kind IN ('LANDING', 'ROVER')),
    profile_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    hazard_version INTEGER NOT NULL,
    mission_cache_key TEXT NOT NULL,
    status TEXT NOT NULL,
    job_id TEXT,
    summary_json JSONB NOT NULL,
    payload_storage_key TEXT NOT NULL,
    result_sha256 TEXT NOT NULL,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pg_mission_results_analysis_kind
    ON mission_results (analysis_id, mission_kind, created_utc DESC);
CREATE INDEX IF NOT EXISTS idx_pg_mission_results_cache_key
    ON mission_results (analysis_id, mission_kind, mission_cache_key);
