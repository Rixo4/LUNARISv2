-- LUNARIS V3.1 Stage 04C (LUNARIS VAULT) — Authoritative PostgreSQL + PostGIS + Supabase Schema
-- Migration 001: Complete multi-tenant schema, IAU_2015:30100 lunar SRID, spatial indexes, and RLS policies.
-- CRITICAL: Never assigns Earth EPSG:4326 or EPSG:3857 to lunar geometries!

CREATE EXTENSION IF NOT EXISTS postgis;

-- Register authoritative spherical Moon 2015 geographic reference (R = 1,737,400 m)
INSERT INTO spatial_ref_sys (srid, auth_name, auth_srid, srtext, proj4text)
VALUES (
    930100,
    'IAU_2015',
    30100,
    'GEOGCS["Moon_2015",DATUM["Moon_2015",SPHEROID["Moon_2015",1737400,0]],PRIMEM["Reference_Meridian",0],UNIT["degree",0.0174532925199433],AUTHORITY["IAU_2015","30100"]]',
    '+proj=longlat +R=1737400 +no_defs'
)
ON CONFLICT (srid) DO NOTHING;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    checksum TEXT NOT NULL,
    applied_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 1. Users & Project Memberships
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    email TEXT UNIQUE,
    display_name TEXT NOT NULL,
    auth_provider TEXT NOT NULL DEFAULT 'supabase',
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    owner_user_id TEXT NOT NULL REFERENCES users(user_id),
    is_public_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS project_memberships (
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('OWNER', 'RESEARCHER', 'REVIEWER', 'VIEWER')),
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (project_id, user_id)
);

-- 2. Datasets, Source Imagery & Terrain Products (references R2/FS keys, NEVER raw raster blobs)
CREATE TABLE IF NOT EXISTS datasets (
    dataset_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    owner_user_id TEXT NOT NULL REFERENCES users(user_id),
    name TEXT NOT NULL,
    tier TEXT NOT NULL,
    coordinate_system_mode TEXT NOT NULL,
    crs_id TEXT,
    lunar_radius_m DOUBLE PRECISION DEFAULT 1737400.0,
    width_px INTEGER NOT NULL,
    height_px INTEGER NOT NULL,
    gsd_m_per_px DOUBLE PRECISION,
    imagery_sha256 TEXT NOT NULL,
    imagery_storage_key TEXT NOT NULL,
    dem_storage_key TEXT,
    coverage_storage_key TEXT,
    aoi_geom geometry(Polygon, 930100),
    coverage_geom geometry(Polygon, 930100),
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_immutable BOOLEAN NOT NULL DEFAULT TRUE,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_datasets_project ON datasets(project_id);
CREATE INDEX IF NOT EXISTS idx_datasets_sha256 ON datasets(imagery_sha256);
CREATE INDEX IF NOT EXISTS idx_datasets_aoi_gist ON datasets USING GIST (aoi_geom);

-- 3. Model Checkpoints & Scientific Evaluation Evidence
CREATE TABLE IF NOT EXISTS model_checkpoints (
    model_id TEXT PRIMARY KEY,
    architecture TEXT NOT NULL,
    checkpoint_available BOOLEAN NOT NULL DEFAULT FALSE,
    checkpoint_sha256 TEXT,
    storage_key TEXT,
    g1_status TEXT NOT NULL DEFAULT 'NOT_PASSED',
    is_fallback BOOLEAN NOT NULL DEFAULT FALSE,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS model_evaluations (
    eval_id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL REFERENCES model_checkpoints(model_id) ON DELETE CASCADE,
    dataset_fingerprint TEXT NOT NULL,
    split_name TEXT NOT NULL,
    box_map50 DOUBLE PRECISION,
    box_map50_95 DOUBLE PRECISION,
    mask_map50 DOUBLE PRECISION,
    mask_map50_95 DOUBLE PRECISION,
    ece DOUBLE PRECISION,
    report_storage_key TEXT,
    evidence_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Analyses, Hazard Configurations & Hazard Versions
CREATE TABLE IF NOT EXISTS hazard_configurations (
    config_hash TEXT PRIMARY KEY,
    config_version TEXT NOT NULL,
    mode TEXT NOT NULL,
    config_json JSONB NOT NULL,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS mission_requirements (
    mission_hash TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    requirements_json JSONB NOT NULL,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analyses (
    analysis_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    owner_user_id TEXT NOT NULL REFERENCES users(user_id),
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id),
    model_id TEXT NOT NULL REFERENCES model_checkpoints(model_id),
    inference_profile TEXT NOT NULL,
    execution_mode TEXT NOT NULL,
    execution_state TEXT NOT NULL,
    idempotency_key TEXT UNIQUE,
    active_revision_id TEXT NOT NULL,
    hazard_version INTEGER NOT NULL DEFAULT 1,
    latest_job_id TEXT,
    baseline_snapshot_key TEXT,
    config_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    manifest_json JSONB,
    evidence_json JSONB,
    is_demonstration BOOLEAN NOT NULL DEFAULT FALSE,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_analyses_project_created ON analyses(project_id, created_utc DESC);

CREATE TABLE IF NOT EXISTS processing_jobs (
    job_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES analyses(analysis_id) ON DELETE CASCADE,
    job_type TEXT NOT NULL,
    queue_backend TEXT NOT NULL,
    status TEXT NOT NULL,
    phase TEXT NOT NULL,
    progress_fraction DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 1,
    cancel_requested BOOLEAN NOT NULL DEFAULT FALSE,
    heartbeat_utc TIMESTAMPTZ,
    payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    result_json JSONB,
    error TEXT,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_jobs_analysis ON processing_jobs(analysis_id);

CREATE TABLE IF NOT EXISTS job_events (
    seq BIGSERIAL PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES processing_jobs(job_id) ON DELETE CASCADE,
    phase TEXT NOT NULL,
    status TEXT NOT NULL,
    progress_fraction DOUBLE PRECISION NOT NULL,
    message TEXT NOT NULL,
    timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Revisions & Review Audit Events
CREATE TABLE IF NOT EXISTS revisions (
    id BIGSERIAL PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES analyses(analysis_id) ON DELETE CASCADE,
    revision_id TEXT NOT NULL,
    parent_revision_id TEXT,
    revision_number INTEGER NOT NULL,
    reviewer_id TEXT NOT NULL,
    catalogue_digest TEXT NOT NULL,
    records_storage_key TEXT NOT NULL,
    summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_demonstration_only BOOLEAN NOT NULL DEFAULT FALSE,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (analysis_id, revision_id)
);

CREATE TABLE IF NOT EXISTS review_events (
    event_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES analyses(analysis_id) ON DELETE CASCADE,
    revision_id TEXT NOT NULL,
    reviewer_id TEXT NOT NULL,
    action TEXT NOT NULL,
    target_boulder_id TEXT,
    reason TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    review_geom_px_json JSONB,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. Lunar Spatial Boulder Catalogue (Preserves IAU_2015:30100 + explicit local AEQD WKT & NULL heights)
CREATE TABLE IF NOT EXISTS boulders (
    id BIGSERIAL PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES analyses(analysis_id) ON DELETE CASCADE,
    revision_id TEXT NOT NULL,
    boulder_id TEXT NOT NULL,
    coordinate_system_mode TEXT NOT NULL,
    crs_id TEXT,
    proj4_local_metric TEXT,
    pixel_centroid_x DOUBLE PRECISION NOT NULL,
    pixel_centroid_y DOUBLE PRECISION NOT NULL,
    projected_centroid_x_m DOUBLE PRECISION,
    projected_centroid_y_m DOUBLE PRECISION,
    lunar_lon_deg DOUBLE PRECISION,
    lunar_lat_deg DOUBLE PRECISION,
    area_m2 DOUBLE PRECISION,
    equivalent_diameter_m DOUBLE PRECISION,
    feret_max_m DOUBLE PRECISION,
    height_m DOUBLE PRECISION,
    confidence_raw DOUBLE PRECISION,
    confidence_calibrated DOUBLE PRECISION,
    dem_slope_deg DOUBLE PRECISION,
    review_status TEXT NOT NULL DEFAULT 'UNREVIEWED',
    uncertainty_flags_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    polygon_px_json JSONB NOT NULL,
    geom_lunar_lonlat geometry(Geometry, 930100),
    centroid_lunar_lonlat geometry(Point, 930100),
    geom_projected_local geometry(Geometry, 0),
    UNIQUE (analysis_id, revision_id, boulder_id)
);
CREATE INDEX IF NOT EXISTS idx_boulders_analysis_rev ON boulders(analysis_id, revision_id);
CREATE INDEX IF NOT EXISTS idx_boulders_diameter ON boulders(analysis_id, revision_id, equivalent_diameter_m);
CREATE INDEX IF NOT EXISTS idx_boulders_geom_lunar ON boulders USING GIST (geom_lunar_lonlat);
CREATE INDEX IF NOT EXISTS idx_boulders_centroid_lunar ON boulders USING GIST (centroid_lunar_lonlat);
CREATE INDEX IF NOT EXISTS idx_boulders_geom_proj ON boulders USING GIST (geom_projected_local);

-- 7. Hazard Versions, Artifacts, Exports & Provenance Manifests
CREATE TABLE IF NOT EXISTS hazard_versions (
    id BIGSERIAL PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES analyses(analysis_id) ON DELETE CASCADE,
    hazard_version INTEGER NOT NULL,
    revision_id TEXT NOT NULL,
    config_json JSONB NOT NULL,
    hazard_summary_json JSONB NOT NULL,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (analysis_id, hazard_version)
);

CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id TEXT PRIMARY KEY,
    project_id TEXT REFERENCES projects(project_id) ON DELETE CASCADE,
    analysis_id TEXT NOT NULL REFERENCES analyses(analysis_id) ON DELETE CASCADE,
    revision_id TEXT NOT NULL,
    hazard_version INTEGER NOT NULL DEFAULT 1,
    kind TEXT NOT NULL,
    relative_name TEXT NOT NULL,
    media_type TEXT NOT NULL,
    size_bytes BIGINT NOT NULL,
    sha256 TEXT NOT NULL,
    storage_key TEXT NOT NULL,
    is_immutable BOOLEAN NOT NULL DEFAULT TRUE,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_artifacts_analysis ON artifacts(analysis_id, kind);
CREATE INDEX IF NOT EXISTS idx_artifacts_sha256 ON artifacts(sha256);

CREATE TABLE IF NOT EXISTS provenance_manifests (
    manifest_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL REFERENCES analyses(analysis_id) ON DELETE CASCADE,
    revision_id TEXT NOT NULL,
    hazard_version INTEGER NOT NULL,
    schema_version TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    manifest_json JSONB NOT NULL,
    created_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Supabase Row-Level Security (RLS) Baseline
ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE datasets ENABLE ROW LEVEL SECURITY;
ALTER TABLE analyses ENABLE ROW LEVEL SECURITY;
ALTER TABLE boulders ENABLE ROW LEVEL SECURITY;
ALTER TABLE artifacts ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE tablename = 'datasets' AND policyname = 'datasets_project_member_select') THEN
        CREATE POLICY datasets_project_member_select ON datasets FOR SELECT
            USING (
                EXISTS (
                    SELECT 1 FROM projects p
                    LEFT JOIN project_memberships pm ON pm.project_id = p.project_id
                    WHERE p.project_id = datasets.project_id
                      AND (p.is_public_demo = TRUE OR pm.user_id = auth.uid()::text)
                )
            );
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE tablename = 'analyses' AND policyname = 'analyses_project_member_select') THEN
        CREATE POLICY analyses_project_member_select ON analyses FOR SELECT
            USING (
                EXISTS (
                    SELECT 1 FROM projects p
                    LEFT JOIN project_memberships pm ON pm.project_id = p.project_id
                    WHERE p.project_id = analyses.project_id
                      AND (p.is_public_demo = TRUE OR pm.user_id = auth.uid()::text)
                )
            );
    END IF;
END $$;
