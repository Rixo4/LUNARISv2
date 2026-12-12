-- LUNARIS V3.1 Stage 04C (LUNARIS VAULT) — SQLite Parity Extension Migration
-- Extends Stage 04A+04B SQLite schema safely without disturbing existing runtime data.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    checksum TEXT NOT NULL,
    applied_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    email TEXT UNIQUE,
    display_name TEXT NOT NULL,
    auth_provider TEXT NOT NULL DEFAULT 'local_demo',
    created_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    owner_user_id TEXT NOT NULL,
    is_public_demo INTEGER NOT NULL DEFAULT 0,
    created_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_memberships (
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('OWNER', 'RESEARCHER', 'REVIEWER', 'VIEWER')),
    created_utc TEXT NOT NULL,
    PRIMARY KEY (project_id, user_id)
);

CREATE TABLE IF NOT EXISTS model_evaluations (
    eval_id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL,
    dataset_fingerprint TEXT NOT NULL,
    split_name TEXT NOT NULL,
    box_map50 REAL,
    box_map50_95 REAL,
    mask_map50 REAL,
    mask_map50_95 REAL,
    ece REAL,
    report_storage_key TEXT,
    evidence_json TEXT NOT NULL,
    created_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hazard_configurations (
    config_hash TEXT PRIMARY KEY,
    config_version TEXT NOT NULL,
    mode TEXT NOT NULL,
    config_json TEXT NOT NULL,
    created_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mission_requirements (
    mission_hash TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    requirements_json TEXT NOT NULL,
    created_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_events (
    event_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    reviewer_id TEXT NOT NULL,
    action TEXT NOT NULL,
    target_boulder_id TEXT,
    reason TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    review_geom_px_json TEXT,
    created_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS boulders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    boulder_id TEXT NOT NULL,
    coordinate_system_mode TEXT NOT NULL,
    crs_id TEXT,
    proj4_local_metric TEXT,
    pixel_centroid_x REAL NOT NULL,
    pixel_centroid_y REAL NOT NULL,
    projected_centroid_x_m REAL,
    projected_centroid_y_m REAL,
    lunar_lon_deg REAL,
    lunar_lat_deg REAL,
    area_m2 REAL,
    equivalent_diameter_m REAL,
    feret_max_m REAL,
    height_m REAL,
    confidence_raw REAL,
    confidence_calibrated REAL,
    dem_slope_deg REAL,
    review_status TEXT NOT NULL DEFAULT 'UNREVIEWED',
    uncertainty_flags_json TEXT NOT NULL DEFAULT '[]',
    polygon_px_json TEXT NOT NULL,
    polygon_lunar_wkt TEXT,
    polygon_projected_wkt TEXT,
    UNIQUE (analysis_id, revision_id, boulder_id)
);
CREATE INDEX IF NOT EXISTS idx_boulders_analysis_rev ON boulders(analysis_id, revision_id);
CREATE INDEX IF NOT EXISTS idx_boulders_diameter ON boulders(analysis_id, revision_id, equivalent_diameter_m);

CREATE TABLE IF NOT EXISTS provenance_manifests (
    manifest_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    hazard_version INTEGER NOT NULL,
    schema_version TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    created_utc TEXT NOT NULL
);

-- Compatibility views aligning Stage 04A/04B table names with Stage 04C Vault schema
CREATE VIEW IF NOT EXISTS model_checkpoints AS SELECT * FROM models;
CREATE VIEW IF NOT EXISTS processing_jobs AS SELECT * FROM jobs;
