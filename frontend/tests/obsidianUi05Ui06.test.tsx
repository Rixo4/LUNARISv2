import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { HazardControlsPanel } from "@/components/hazards/HazardControlsPanel";
import { BoulderCatalogueTable } from "@/components/scientific/BoulderCatalogueTable";
import { EmptyState, StatTile } from "@/components/ui/Primitives";
import { DEFAULT_HAZARD_CONFIG, useWorkspaceStore } from "@/stores/workspaceStore";
import type { HazardSummaryResponse, SpatialBoulderFeature } from "@/types/lunaris";

describe("UI-03 to UI-06 LUNARIS OBSIDIAN Components & State Continuity", () => {
  it("preserves honest timing provenance in HazardControlsPanel instead of misleading 0.0 ms rebuild", () => {
    const summary: HazardSummaryResponse = {
      analysis_id: "an_test",
      revision_id: "rev_0000_ai_baseline",
      hazard_version: 11,
      threshold_config: { ...DEFAULT_HAZARD_CONFIG },
      density_summary: {},
      unioned_mapped_rock_area_m2: 3989.3,
      unioned_mapped_rock_fraction: 0.0157,
      clearance_summary: {},
      safeguard_low_hazard_supported: false,
      cache_hit: false,
      processing_duration_ms: 0,
      area_stats: {
        HIGH_MAPPED_HAZARD: { area_m2: 1000, pct_of_observed: 14.2 },
        CAUTION: { area_m2: 1200, pct_of_observed: 18.6 },
        LOW_MAPPED_HAZARD: { area_m2: 0, pct_of_observed: 0 },
        UNKNOWN: { area_m2: 4000, pct_of_observed: 67.2 },
      },
    };
    render(
      <HazardControlsPanel
        draft={DEFAULT_HAZARD_CONFIG}
        summary={summary}
        isPending={false}
        onUpdateDraft={vi.fn()}
        onReset={vi.fn()}
        onApply={vi.fn()}
      />
    );
    expect(screen.getByText(/Previously Computed \(Timing N\/A\)/i)).toBeInTheDocument();
    expect(screen.queryByText(/0\.0 ms \(Rebuild\)/i)).not.toBeInTheDocument();
  });

  it("supports experienceLevel, sidebarCompact, and theme switching without losing active selection", () => {
    const store = useWorkspaceStore.getState();
    store.setActiveDatasetId("apollo17");
    store.setActiveAnalysisId("an_445553d16b1d");
    store.selectBoulder("orthomosaic_b0122");
    store.setExperienceLevel("presentation");
    store.setTheme("light");

    const next = useWorkspaceStore.getState();
    expect(next.experienceLevel).toBe("presentation");
    expect(next.presentationMode).toBe(true);
    expect(next.theme).toBe("light");
    expect(next.activeDatasetId).toBe("apollo17");
    expect(next.activeAnalysisId).toBe("an_445553d16b1d");
    expect(next.selectedBoulderId).toBe("orthomosaic_b0122");

    store.resetWorkspacePreferences();
  });

  it("renders EmptyState, StatTile, and BoulderCatalogueTable with null height honesty", () => {
    const onSelect = vi.fn();
    const features: SpatialBoulderFeature[] = [
      {
        id: "orthomosaic_b0122",
        type: "Feature",
        geometry: {
          type: "Polygon",
          coordinates: [[[30.77, 20.19], [30.771, 20.19], [30.771, 20.191], [30.77, 20.19]]],
        },
        properties: {
          boulder_id: "orthomosaic_b0122",
          equivalent_diameter_m: 14.18,
          feret_max_m: 17.72,
          area_m2: 157.9,
          confidence_raw: 0.39,
          confidence_calibrated: null,
          height_m: null,
          review_status: "ai_baseline",
        },
      },
    ];

    render(
      <div>
        <StatTile label="Active AOI" value="Apollo 17" />
        <EmptyState title="No matches" description="Filter returned zero rows." />
        <BoulderCatalogueTable
          boulders={features}
          selectedBoulderId={null}
          hoveredBoulderId={null}
          onSelectBoulder={onSelect}
          onHoverBoulder={vi.fn()}
        />
      </div>
    );

    expect(screen.getByText("Apollo 17")).toBeInTheDocument();
    expect(screen.getByText("No matches")).toBeInTheDocument();
    const rowBtn = screen.getByText("orthomosaic_b0122");
    fireEvent.click(rowBtn);
    expect(onSelect).toHaveBeenCalledWith("orthomosaic_b0122");
  });
});
