# LUNARIS V3.1 — Scientific Export Bundle Guide (`LUNARIS_ANALYSIS/`)

## 1. Export Structure (`science/exports/packager.py`)
```text
LUNARIS_ANALYSIS/
├── analysis_manifest.json          # Strict JSON schema_version "1.0" manifest
├── scientific_summary.json         # Six-domain frontend EvidenceDashboardSummary
├── provenance.json                 # Hashes, software versions & runtimes
├── README.md                       # CRS, physical units, G1/G2 gate caveats
├── catalogues/
│   ├── boulder_catalogue.csv
│   ├── boulder_catalogue.json
│   └── boulder_features.lunar.geojson  # LunarFeatureCollection (Moon Sphere R=1,737,400 m)
├── rasters/
│   ├── hazard_classification.tif
│   ├── boulder_density.tif
│   ├── maximum_diameter.tif
│   ├── rock_abundance.tif
│   ├── clearance.tif
│   ├── slope.tif                   # Omitted cleanly if DEM absent
│   └── uncertainty_layers/         # Exported in scientific/research modes
├── reports/                        # verification_audit, photometry_report, population_report
├── visualizations/                 # Referenced PNG diagnostics
└── checksums.sha256                # Byte-verified SHA-256 digests of every exported file
```

## 2. Guarantees
- Optional unavailable layers are omitted rather than zero-padded or synthesized.
- `create_zip=True` produces `LUNARIS_ANALYSIS.zip` alongside the bundle directory.
- Generated large export artifacts under `science/reports/*/export_bundle/` and `*.tif` / `*.zip` are gitignored to keep repository history clean.
