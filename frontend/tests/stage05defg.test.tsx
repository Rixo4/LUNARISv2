import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CommandPalette, type PaletteCommand } from "@/components/command/CommandPalette";
import { KeyboardShortcutsModal } from "@/components/command/KeyboardShortcutsModal";
import { JobsAndExportsPanel } from "@/components/jobs/JobsAndExportsPanel";
import { HumanVerificationPanel } from "@/components/reviews/HumanVerificationPanel";
import { BoulderCatalogueTable } from "@/components/scientific/BoulderCatalogueTable";
import LunarTerrain3DViewer from "@/components/viewer/LunarTerrain3DViewer";
import { useWorkspaceStore } from "@/stores/workspaceStore";
import type { SpatialBoulderFeature } from "@/types/lunaris";

const SAMPLE_BOULDERS: SpatialBoulderFeature[] = [
  {
    type: "Feature",
    id: "orthomosaic_b0001",
    geometry: {
      type: "Polygon",
      coordinates: [[[30.768, 20.19], [30.769, 20.19], [30.769, 20.189], [30.768, 20.19]]],
    },
    properties: {
      boulder_id: "orthomosaic_b0001",
      feret_max_m: 10.21,
      equivalent_diameter_m: 8.27,
      confidence_raw: 0.66,
      height_m: null,
    },
  },
  {
    type: "Feature",
    id: "orthomosaic_b0002",
    geometry: {
      type: "Polygon",
      coordinates: [[[30.77, 20.191], [30.7702, 20.191], [30.7702, 20.1908], [30.77, 20.191]]],
    },
    properties: {
      boulder_id: "orthomosaic_b0002",
      feret_max_m: 2.4,
      equivalent_diameter_m: 2.1,
      confidence_raw: 0.42,
      height_m: null,
    },
  },
];

describe("Stage 05D-05G Controls, Terrain Fallback & Immersion Tests", () => {
  it("supports fuzzy filtering, keyboard selection & gated command blocking in CommandPalette", () => {
    const onRun = vi.fn();
    const onGated = vi.fn();
    const onClose = vi.fn();
    const cmds: PaletteCommand[] = [
      { id: "v3", category: "Viewport", label: "Switch to DEM-Derived 3D Terrain", run: onRun },
      {
        id: "phot",
        category: "Gated",
        label: "Run Shadow Height Photometry",
        disabled: true,
        disabledReason: "SOLAR_GEOMETRY_UNAVAILABLE",
        run: onGated,
      },
    ];

    render(<CommandPalette open={true} commands={cmds} reducedMotion={true} onClose={onClose} />);
    const input = screen.getByLabelText("Search workspace commands");
    fireEvent.change(input, { target: { value: "terrain" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onRun).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);

    fireEvent.change(input, { target: { value: "photometry" } });
    expect(screen.getByText(/SOLAR_GEOMETRY_UNAVAILABLE/)).toBeInTheDocument();
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onGated).not.toHaveBeenCalled();
  });

  it("renders KeyboardShortcutsModal with navigation and vertex undo bindings", () => {
    render(<KeyboardShortcutsModal open={true} onClose={() => {}} />);
    expect(screen.getByText("Keyboard Shortcuts")).toBeInTheDocument();
    expect(screen.getByText("Ctrl + K")).toBeInTheDocument();
    expect(screen.getByText("Ctrl + Shift + Z")).toBeInTheDocument();
  });

  it("manages polygon vertex undo/redo, 512-vertex cap & preference reset in workspaceStore", () => {
    const store = useWorkspaceStore.getState();
    store.resetWorkspacePreferences();
    store.startPolygonDraft({
      mode: "draw_new",
      actionKind: "add_missed_boulder",
      initialPoints: [[10, 10], [20, 10], [20, 20]],
    });
    store.setPolygonPoints([[10, 10], [20, 10], [20, 20], [10, 20]], true);
    expect(useWorkspaceStore.getState().polygonDraft.pointsPx).toHaveLength(4);

    store.undoPolygonEdit();
    expect(useWorkspaceStore.getState().polygonDraft.pointsPx).toHaveLength(3);

    store.redoPolygonEdit();
    expect(useWorkspaceStore.getState().polygonDraft.pointsPx).toHaveLength(4);

    // 512 vertex backend security limit honored strictly
    const oversized = Array.from({ length: 600 }, (_, i): [number, number] => [i, i]);
    store.setPolygonPoints(oversized, true);
    expect(useWorkspaceStore.getState().polygonDraft.pointsPx).toHaveLength(512);

    store.togglePresentationMode();
    expect(useWorkspaceStore.getState().presentationMode).toBe(true);
    store.resetWorkspacePreferences();
    expect(useWorkspaceStore.getState().presentationMode).toBe(false);
    expect(useWorkspaceStore.getState().theme).toBe("dark");
  });

  it("filters BoulderCatalogueTable by ID and size band while preserving null heights", () => {
    const onSelect = vi.fn();
    render(
      <BoulderCatalogueTable
        boulders={SAMPLE_BOULDERS}
        selectedBoulderId="orthomosaic_b0001"
        hoveredBoulderId={null}
        onSelectBoulder={onSelect}
        onHoverBoulder={() => {}}
      />
    );
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThanOrEqual(1);

    fireEvent.change(screen.getByLabelText("Filter by physical size band"), { target: { value: "sub3" } });
    expect(screen.queryByText("orthomosaic_b0001")).not.toBeInTheDocument();
    expect(screen.getByText("orthomosaic_b0002")).toBeInTheDocument();
  });

  it("renders DEM-derived 2D Relief WebGL fallback cleanly when WebGL is disabled or unavailable", () => {
    render(
      <LunarTerrain3DViewer
        analysisId="an_demo"
        terrainMeta={{
          analysis_id: "an_demo",
          available: true,
          lunar_reference_radius_m: 1_737_400,
          crs_id: "IAU_2015:30100",
          native_dem_resolution_m: 2.0,
          elevation_bounds_m: [-2640, -2590],
          max_slope_deg: 24.5,
          resolves_individual_boulders: false,
          limitations: [],
        }}
        terrainGrid={{
          analysis_id: "an_demo",
          available: true,
          stride: 2,
          rows: 3,
          cols: 3,
          elevation_grid_m: [
            [-2620, -2615, -2610],
            [-2618, -2612, -2608],
            [-2615, -2609, -2604],
          ],
          bounds_lonlat_deg: [30.76, 20.18, 30.78, 20.2],
        }}
        isLoading={false}
        layers={[
          {
            layer_id: "orthomosaic",
            title: "Lunar Orthomosaic Imagery",
            layer_type: "rendered_overlay",
            raster_kind: "continuous",
            availability_status: "AVAILABLE",
            units: "dn",
            crs_id: "IAU_2015:30100",
            coordinate_system_mode: "lunar_georeferenced",
            native_resolution_m: 0.6,
            visualization_resolution_m: 0.6,
            width_px: 840,
            height_px: 840,
            bounds_projected_m: [-4252458, 612000, -4251954, 612504],
            bounds_lonlat_deg: [30.7628, 20.1824, 30.7805, 20.199],
            zoom_range: [0, 2],
            tile_scheme_id: "lunaris-local-pyramid-v1",
            artifact_version: "v1",
            nodata_value: null,
            cog_available: false,
            cog_artifact_id: null,
            legend: { kind: "continuous" },
            limitations: [],
            provenance: {},
            urls: {},
          },
        ]}
        activeOverlayId="orthomosaic"
        onChangeOverlayId={() => {}}
        verticalExaggeration={2.0}
        onChangeExaggeration={() => {}}
        boulders={SAMPLE_BOULDERS}
        selectedBoulderId="orthomosaic_b0001"
        hoveredBoulderId={null}
        showPolygons={true}
        cameraCommand={null}
        activeInspectLayerId="hazard_classification"
        force2DFallback={true}
        onSelectBoulder={() => {}}
        onSelectCell={() => {}}
      />
    );
    expect(screen.getByTestId("terrain-3d-fallback-canvas")).toBeInTheDocument();
    expect(screen.getByText(/WebGL fallback active/i)).toBeInTheDocument();
  });

  it("exposes demonstration-only label, baseline immutability & SHA-256 export links", () => {
    render(
      <HumanVerificationPanel
        analysisId="an_demo"
        activeRevisionId="rev_0000_ai_baseline"
        isDemonstration={true}
        selectedBoulderId="orthomosaic_b0001"
        boulderFeatures={SAMPLE_BOULDERS}
        revisions={[]}
        polygonDraft={{
          mode: "idle",
          actionKind: "add_missed_boulder",
          targetBoulderId: null,
          pointsPx: [],
          undoStack: [],
          redoStack: [],
          selectedVertexIndex: null,
        }}
        isSubmitting={false}
        isRestoring={false}
        onStartPolygonDraft={() => {}}
        onUndoPolygon={() => {}}
        onRedoPolygon={() => {}}
        onCancelDraft={() => {}}
        onSubmitReview={() => {}}
        onRestoreRevision={() => {}}
        onRefreshRevisions={() => {}}
        extractSelectedPolygonPx={() => [[10, 10], [20, 10], [20, 20]]}
      />
    );
    expect(screen.getByText(/never overwrites/i)).toBeInTheDocument();

    render(
      <JobsAndExportsPanel
        analysisId="an_demo"
        activeJobId={null}
        jobEvents={[]}
        exportsData={{
          analysis_id: "an_demo",
          zip_available: true,
          latest_zip: {
            artifact_id: "art_zip_1",
            analysis_id: "an_demo",
            revision_id: "rev_0000_ai_baseline",
            hazard_version: 1,
            kind: "export_zip",
            relative_name: "LUNARIS_ANALYSIS.zip",
            media_type: "application/zip",
            size_bytes: 204800,
            sha256: "abcdef1234567890abcdef1234567890",
            download_url: "/v1/artifacts/art_zip_1/download",
            created_utc: "2026-12-09T09:00:00Z",
          },
          export_artifact_count: 1,
          artifacts: [],
        }}
        isCreatingExport={false}
        onCancelJob={() => {}}
        onTriggerExport={() => {}}
        onRefreshExports={() => {}}
      />
    );
    expect(screen.getByText(/Download ZIP/i)).toHaveAttribute(
      "href",
      expect.stringContaining("/v1/analyses/an_demo/exports?download_zip=true")
    );
  });
});
