import { describe, expect, it, vi } from "vitest";
import { LunarisApiClient, LunarisApiError } from "@/lib/api/client";
import { formatHeightHonest, formatLunarLonLat, formatNullableNumber } from "@/lib/utilities/format";
import { DEFAULT_HAZARD_CONFIG, useWorkspaceStore } from "@/stores/workspaceStore";

describe("Scientific Null Formatting & Honesty", () => {
  it("never coerces missing physical heights or coordinates to zero", () => {
    expect(formatHeightHonest(null)).toBe("Unavailable (solar geometry missing)");
    expect(formatHeightHonest(undefined)).toBe("Unavailable (solar geometry missing)");
    expect(formatHeightHonest(0)).toBe("0.00 m");
    expect(formatLunarLonLat(null, null)).toBe("Image-local (no lunar lon/lat)");
    expect(formatNullableNumber(null, 2, "deg")).toBe("Unavailable");
    expect(formatNullableNumber(0, 2, "deg")).toBe("0.00 deg");
  });
});

describe("Typed LunarisApiClient", () => {
  it("builds deterministic tile/preview URLs and injects correlation headers", async () => {
    const client = new LunarisApiClient("http://127.0.0.1:8000");
    client.setAuthToken("secret_jwt_123");
    expect(
      client.buildLayerTileUrl("an_1", "hazard_classification", 1, 0, 1, {
        version: "rev_0000:h2",
        opacity: 0.75,
      })
    ).toBe("http://127.0.0.1:8000/v1/analyses/an_1/layers/hazard_classification/tiles/1/0/1?v=rev_0000%3Ah2&opacity=0.75");

    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            error: "forbidden",
            detail: "Cross-project access denied.",
            correlation_id: "cid_test",
          }),
          { status: 403, headers: { "Content-Type": "application/json", "X-Correlation-ID": "cid_test" } }
        )
      )
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(client.listDatasets()).rejects.toBeInstanceOf(LunarisApiError);
    try {
      await client.listDatasets();
    } catch (err) {
      const apiErr = err as LunarisApiError;
      expect(apiErr.status).toBe(403);
      expect(apiErr.correlationId).toBe("cid_test");
      expect(apiErr.detail).toContain("Cross-project");
    }

    const calledInit = fetchMock.mock.calls[0][1] as RequestInit;
    const hdrs = calledInit.headers as Headers;
    expect(hdrs.get("Authorization")).toBe("Bearer secret_jwt_123");
    expect(hdrs.get("X-Correlation-ID")).toMatch(/^ui_/);
    vi.unstubAllGlobals();
  });
});

describe("Zustand Workspace State Store", () => {
  it("manages theme, drafts, boulder selection & layer toggles without losing active analysis", () => {
    const store = useWorkspaceStore.getState();
    store.setActiveAnalysisId("an_demo_apollo17");
    store.toggleLayer("terrain_slope", true);
    store.updateHazardDraft({ diameter_low_upper_m: 2.75 });
    store.selectBoulder("B_0042");
    store.toggleTheme();

    const updated = useWorkspaceStore.getState();
    expect(updated.activeAnalysisId).toBe("an_demo_apollo17");
    expect(updated.enabledLayers.terrain_slope).toBe(true);
    expect(updated.hazardDraft.diameter_low_upper_m).toBe(2.75);
    expect(updated.selectedBoulderId).toBe("B_0042");
    expect(updated.activeRightTab).toBe("intelligence");
    expect(updated.theme).toBe("light");

    updated.resetHazardDraft();
    expect(useWorkspaceStore.getState().hazardDraft.diameter_low_upper_m).toBe(
      DEFAULT_HAZARD_CONFIG.diameter_low_upper_m
    );
    updated.setTheme("dark");
  });
});
