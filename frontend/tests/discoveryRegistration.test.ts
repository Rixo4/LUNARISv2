import { describe, expect, it } from "vitest";
import {
  extractSpatialRegistration,
  isBuiltInDemoDataset,
  isValidLonLatBounds,
} from "@/lib/lunar/discoveryLocalization";
import type { AnalysisSummaryItem, DatasetSummaryResponse, VisualizationLayerDescriptor } from "@/types/lunaris";
import { useDiscoveryStore } from "@/stores/discoveryStore";

describe("LUNARIS Discovery Mode spatial registration", () => {
  const userGeoDataset: DatasetSummaryResponse = {
    dataset_id: "ds_user_tycho_01",
    name: "User Tycho Region GeoTIFF",
    tier: "tier_a_geotiff",
    coordinate_system_mode: "lunar_georeferenced",
    crs_id: "IAU_2015:30100",
    width_px: 1024,
    height_px: 1024,
    gsd_m_per_px: 0.8,
    imagery_sha256: "abc123",
    has_dem: true,
    has_coverage_mask: true,
    is_immutable: false,
    created_utc: "2026-12-11T08:00:00Z",
  };

  const userAnalysis: AnalysisSummaryItem = {
    analysis_id: "an_user_tycho_01",
    dataset_id: "ds_user_tycho_01",
    model_id: "lunaris-v3-exp-c-yolo26s-seg",
    inference_profile: "regional_scan",
    execution_mode: "scientific",
    execution_state: "COMPLETED",
    active_revision_id: "rev_0000_ai_baseline",
    hazard_version: 1,
    latest_job_id: "job_1",
    is_demonstration: false,
    created_utc: "2026-12-11T08:01:00Z",
    updated_utc: "2026-12-11T08:02:00Z",
  };

  const orthoLayer = {
    layer_id: "orthomosaic",
    crs_id: "IAU_2015:30100",
    native_resolution_m: 0.8,
    width_px: 1024,
    height_px: 1024,
    bounds_lonlat_deg: [-11.4, -43.35, -11.3, -43.28],
    bounds_projected_m: [-345000, -1315000, -342000, -1312000],
  } as unknown as VisualizationLayerDescriptor;

  it("validates lunar lon/lat bounding boxes strictly", () => {
    expect(isValidLonLatBounds([-11.4, -43.35, -11.3, -43.28])).toBe(true);
    expect(isValidLonLatBounds([30.8, 20.1, 30.7, 20.2])).toBe(false); // west >= east
    expect(isValidLonLatBounds([0, 95, 1, 96])).toBe(false); // out of latitude range
    expect(isValidLonLatBounds(null)).toBe(false);
  });

  it("excludes default Apollo 17 and demonstration datasets from user discoveries", () => {
    const apolloDemo: DatasetSummaryResponse = { ...userGeoDataset, dataset_id: "apollo17", is_immutable: true };
    expect(isBuiltInDemoDataset(apolloDemo, null)).toBe(true);
    expect(
      extractSpatialRegistration({
        dataset: apolloDemo,
        analysis: { ...userAnalysis, is_demonstration: true },
        orthomosaicLayer: orthoLayer,
        apiBaseUrl: "http://127.0.0.1:8000",
      })
    ).toBeNull();
  });

  it("extracts exact footprint, CRS, resolution, and center for user georeferenced imagery", () => {
    const rec = extractSpatialRegistration({
      dataset: userGeoDataset,
      analysis: userAnalysis,
      orthomosaicLayer: orthoLayer,
      apiBaseUrl: "http://127.0.0.1:8000",
    });
    expect(rec).not.toBeNull();
    expect(rec?.registration.crsId).toBe("IAU_2015:30100");
    expect(rec?.registration.resolutionMPerPx).toBe(0.8);
    expect(rec?.registration.centerLonDeg).toBeCloseTo(-11.35, 5);
    expect(rec?.registration.centerLatDeg).toBeCloseTo(-43.315, 5);
    expect(rec?.previewUrl).toBe("http://127.0.0.1:8000/v1/analyses/an_user_tycho_01/layers/orthomosaic/preview");
  });

  it("never fabricates coordinates for non-georeferenced PNG/JPG datasets", () => {
    const nonGeo: DatasetSummaryResponse = {
      ...userGeoDataset,
      dataset_id: "ds_png_crop",
      tier: "tier_b_nongeoreferenced",
      coordinate_system_mode: "image_local",
      crs_id: null,
    };
    const rec = extractSpatialRegistration({
      dataset: nonGeo,
      analysis: null,
      orthomosaicLayer: null,
      apiBaseUrl: "http://127.0.0.1:8000",
    });
    expect(rec).toBeNull();
  });

  it("preserves previous discoveries when new discoveries are merged", () => {
    const first = extractSpatialRegistration({
      dataset: userGeoDataset,
      analysis: userAnalysis,
      orthomosaicLayer: orthoLayer,
      apiBaseUrl: "http://127.0.0.1:8000",
    })!;
    const second = extractSpatialRegistration({
      dataset: { ...userGeoDataset, dataset_id: "ds_user_mare_02", name: "User Mare Sample" },
      analysis: { ...userAnalysis, analysis_id: "an_user_mare_02", dataset_id: "ds_user_mare_02", updated_utc: "2026-12-11T09:00:00Z" },
      orthomosaicLayer: { ...orthoLayer, bounds_lonlat_deg: [23.4, 0.6, 23.5, 0.7] } as unknown as VisualizationLayerDescriptor,
      apiBaseUrl: "http://127.0.0.1:8000",
    })!;

    useDiscoveryStore.getState().mergeRegisteredDiscoveries([first]);
    useDiscoveryStore.getState().mergeRegisteredDiscoveries([second]);
    const list = useDiscoveryStore.getState().registeredDiscoveries;
    expect(list.map((d) => d.datasetId)).toContain("ds_user_tycho_01");
    expect(list.map((d) => d.datasetId)).toContain("ds_user_mare_02");
  });
});
