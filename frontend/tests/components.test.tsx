import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { ConnectionAndGateBar } from "@/components/feedback/ConnectionAndGateBar";
import { HazardControlsPanel } from "@/components/hazards/HazardControlsPanel";
import { LayerManagerPanel } from "@/components/layers/LayerManagerPanel";
import { BoulderInspector } from "@/components/scientific/BoulderInspector";
import { HazardClassBadge } from "@/components/ui/Primitives";
import { DEFAULT_HAZARD_CONFIG } from "@/stores/workspaceStore";
import type { VisualizationLayerDescriptor } from "@/types/lunaris";

describe("Scientific UI Components & Invariants", () => {
  it("renders non-color text indicators on every HazardClassBadge", () => {
    render(
      <div>
        <HazardClassBadge hazardClass="LOW_MAPPED_HAZARD" />
        <HazardClassBadge hazardClass="CAUTION" />
        <HazardClassBadge hazardClass="HIGH_MAPPED_HAZARD" />
        <HazardClassBadge hazardClass="UNKNOWN" />
      </div>
    );
    expect(screen.getByText("LOW MAPPED")).toBeInTheDocument();
    expect(screen.getByText("CAUTION")).toBeInTheDocument();
    expect(screen.getByText("HIGH HAZARD")).toBeInTheDocument();
    expect(screen.getByText("UNKNOWN")).toBeInTheDocument();
  });

  it("never conflates healthy HTTP with G1/G2 scientific approval", () => {
    render(
      <ConnectionAndGateBar
        health={{ status: "ok", service: "LUNARIS", version: "3.1", stage: "04F", g1_detector_passed: false, g2_scientific_release_passed: false }}
        readiness={{
          ready: true,
          api_service: { available: true, detail: "ok" },
          science_worker: { available: true, detail: "ok" },
          geo_bridge: { available: true, detail: "ok" },
          model_artifacts: { available: true, detail: "ok" },
          scientific_data: { available: true, detail: "ok" },
          persistence_and_storage: { available: true, detail: "ok" },
          optional_redis_queue: { available: false, detail: "local" },
          g1_detector_passed: false,
          g2_scientific_release_passed: false,
        }}
      />
    );
    expect(screen.getByText("API READY")).toBeInTheDocument();
    expect(screen.getByText(/G1: NOT_PASSED/)).toBeInTheDocument();
    expect(screen.getByText("G2: PENDING")).toBeInTheDocument();
  });

  it("preserves height_m=null honestly in BoulderInspector", () => {
    render(
      <BoulderInspector
        isLoading={false}
        detail={{
          analysis_id: "an_1",
          boulder_id: "B_001",
          revision_id: "rev_0000_ai_baseline",
          record: {
            boulder_id: "B_001",
            source_image: "orthomosaic.tif",
            model_id: "lunaris-v3-exp-c-yolo26s-seg",
            checkpoint_sha256: "373073d0b41b7102",
            profile_id: "regional_scan",
            confidence_raw: 0.78,
            confidence_calibrated: null,
            bbox_px: [10, 10, 20, 20],
            polygon_px: [[10, 10], [20, 10], [20, 20]],
            pixel_centroid: [15, 15],
            projected_centroid_m: [-4252200, 612250],
            lunar_lon_lat_deg: [30.771, 20.19],
            crs: null,
            gsd_m_per_px: 0.6,
            pixel_area: 45,
            area_m2: 16.2,
            feret_max_px: 8.5,
            feret_max_m: 5.1,
            feret_min_px: 6.0,
            feret_min_m: 3.6,
            equivalent_diameter_px: 7.5,
            equivalent_diameter_m: 4.5,
            major_axis_m: 5.0,
            minor_axis_m: 3.6,
            aspect_ratio: 1.39,
            perimeter_m: 15.2,
            height_m: null,
            dem_elevation_m: -2630.5,
            dem_slope_deg: 4.2,
            coverage_valid: true,
            uncertainty_flags: ["BELOW_G1_THRESHOLD"],
            detectability_note: "Detection confidence != landing safety",
            provenance: {},
            polygon_projected_m: null,
            polygon_lunar_lon_lat_deg: null,
            uncertainty: {},
          },
        }}
      />
    );
    expect(screen.getByText("Unavailable (solar geometry missing)")).toBeInTheDocument();
    expect(screen.getByText(/detector score != safety/)).toBeInTheDocument();
  });

  it("disables MISSING_REQUIRED_DATA layers and renders actionable explanation", () => {
    const layers: VisualizationLayerDescriptor[] = [
      {
        layer_id: "terrain_slope",
        title: "Terrain Slope",
        layer_type: "terrain_elevation",
        raster_kind: "continuous",
        availability_status: "MISSING_REQUIRED_DATA",
        units: "degrees",
        crs_id: null,
        coordinate_system_mode: "image_local",
        native_resolution_m: null,
        visualization_resolution_m: null,
        width_px: 100,
        height_px: 100,
        bounds_projected_m: [0, 0, 100, 100],
        bounds_lonlat_deg: null,
        zoom_range: [0, 0],
        tile_scheme_id: "lunaris-local-pyramid-v1",
        artifact_version: "rev_0:h1",
        nodata_value: -9999,
        cog_available: false,
        cog_artifact_id: null,
        legend: { kind: "continuous" },
        limitations: ["No DEM uploaded with this Tier B image; slope remains unavailable."],
        provenance: {},
        urls: {},
      },
    ];
    render(
      <LayerManagerPanel
        layers={layers}
        enabledLayers={{}}
        layerOpacities={{}}
        activeInspectLayerId="hazard_classification"
        boulderFilters={{ minConfidence: null, minDiameterM: null, geometryMode: "simplified", showPolygons: true, showCentroids: false }}
        onToggleLayer={vi.fn()}
        onSetOpacity={vi.fn()}
        onSetInspectLayer={vi.fn()}
        onUpdateBoulderFilters={vi.fn()}
      />
    );
    const toggleBtn = screen.getByLabelText("Toggle layer Terrain Slope");
    expect(toggleBtn).toBeDisabled();
    expect(screen.getByText(/No DEM uploaded with this Tier B image/)).toBeInTheDocument();
  });

  it("displays 0% LOW_MAPPED_HAZARD honestly when G1 safeguard blocks safe classification", () => {
    render(
      <HazardControlsPanel
        draft={DEFAULT_HAZARD_CONFIG}
        isPending={false}
        onUpdateDraft={vi.fn()}
        onReset={vi.fn()}
        onApply={vi.fn()}
        summary={{
          analysis_id: "an_1",
          revision_id: "rev_0000_ai_baseline",
          hazard_version: 2,
          threshold_config: {},
          area_stats: {
            HIGH_MAPPED_HAZARD: { cell_count: 100, area_m2: 100, pct_of_observed: 12.5 },
            CAUTION: { cell_count: 200, area_m2: 200, pct_of_observed: 25.0 },
            LOW_MAPPED_HAZARD: { cell_count: 0, area_m2: 0, pct_of_observed: 0.0 },
            UNKNOWN: { cell_count: 500, area_m2: 500, pct_of_observed: 62.5 },
          },
          density_summary: {},
          unioned_mapped_rock_area_m2: 3989,
          unioned_mapped_rock_fraction: 0.015,
          clearance_summary: {},
          safeguard_low_hazard_supported: false,
          cache_hit: true,
          processing_duration_ms: 68.4,
        }}
      />
    );
    expect(screen.getByText(/LOW_MAPPED_HAZARD remains blocked/)).toBeInTheDocument();
    expect(screen.getByText("0.0%")).toBeInTheDocument();
  });
});
