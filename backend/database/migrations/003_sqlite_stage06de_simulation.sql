-- LUNARIS V3.1 Stage 06D/06E Simulation, Scenario & Comparison Persistence (SQLite)

CREATE TABLE IF NOT EXISTS mission_scenarios (
    scenario_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL,
    project_id TEXT NOT NULL DEFAULT 'proj_local_demo',
    owner_user_id TEXT NOT NULL DEFAULT 'local_demo',
    label TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    hazard_version INTEGER NOT NULL,
    scenario_digest TEXT NOT NULL,
    parent_scenario_id TEXT,
    payload_json TEXT NOT NULL,
    created_utc TEXT NOT NULL,
    FOREIGN KEY (analysis_id) REFERENCES analyses (analysis_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_mission_scenarios_analysis
    ON mission_scenarios (analysis_id, created_utc DESC);

CREATE TABLE IF NOT EXISTS mission_sim_results (
    result_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL,
    project_id TEXT NOT NULL DEFAULT 'proj_local_demo',
    owner_user_id TEXT NOT NULL DEFAULT 'local_demo',
    result_kind TEXT NOT NULL CHECK (result_kind IN ('SIMULATION', 'COMPARISON')),
    profile_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    hazard_version INTEGER NOT NULL,
    cache_key TEXT NOT NULL,
    status TEXT NOT NULL,
    job_id TEXT,
    summary_json TEXT NOT NULL,
    payload_storage_key TEXT NOT NULL,
    result_sha256 TEXT NOT NULL,
    created_utc TEXT NOT NULL,
    FOREIGN KEY (analysis_id) REFERENCES analyses (analysis_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_mission_sim_results_kind
    ON mission_sim_results (analysis_id, result_kind, created_utc DESC);
CREATE INDEX IF NOT EXISTS idx_mission_sim_results_cache
    ON mission_sim_results (analysis_id, result_kind, cache_key);
