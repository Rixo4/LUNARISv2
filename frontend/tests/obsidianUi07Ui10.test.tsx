import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

const pushMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: vi.fn() }),
  usePathname: () => "/mission",
}));

import { GuidedExperienceBar } from "@/components/demo/GuidedExperienceBar";
import { PRESENTATION_SCENES, PresentationShowcase } from "@/components/demo/PresentationShowcase";
import { useWorkspaceStore } from "@/stores/workspaceStore";

describe("UI-07 to UI-10 LUNARIS OBSIDIAN Navigator, Studio & Immersion", () => {
  beforeEach(() => {
    pushMock.mockReset();
    useWorkspaceStore.setState({
      experienceLevel: "professional",
      presentationMode: false,
      theme: "dark",
      reducedMotionPref: "system",
      roverStartPx: [160, 220],
      roverDestPx: [620, 560],
    });
  });

  it("renders all 9 PresentationShowcase scenes with cached honesty and keyboard navigation", () => {
    expect(PRESENTATION_SCENES).toHaveLength(9);
    useWorkspaceStore.setState({ experienceLevel: "presentation", presentationMode: true });

    render(<PresentationShowcase />);
    expect(screen.getByText(/STARFORGE FINALS SHOWCASE · SCENE 01 \/ 09/i)).toBeInTheDocument();
    expect(screen.getByText(/CACHED DEMO · G1\/G2 UNPASSED/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Next$/i }));
    expect(screen.getByText(/SCENE 02 \/ 09/i)).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(screen.getByText(/SCENE 03 \/ 09/i)).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(useWorkspaceStore.getState().presentationMode).toBe(false);
    expect(useWorkspaceStore.getState().experienceLevel).toBe("professional");
  });

  it("renders GuidedExperienceBar for guided mode and exits cleanly to professional", () => {
    useWorkspaceStore.setState({ experienceLevel: "guided", presentationMode: false });
    render(<GuidedExperienceBar />);

    expect(screen.getByText(/Step 5\/7 · Mission Planner/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(pushMock).toHaveBeenCalledWith("/reports");

    fireEvent.click(screen.getByRole("button", { name: /Pro Mode/i }));
    expect(useWorkspaceStore.getState().experienceLevel).toBe("professional");
  });

  it("preserves mission & accessibility preferences in workspaceStore", () => {
    const store = useWorkspaceStore.getState();
    store.setRoverStartPx([200, 240]);
    store.setRoverDestPx([500, 480]);
    store.setReducedMotionPref("reduce");
    store.setTheme("light");

    const updated = useWorkspaceStore.getState();
    expect(updated.roverStartPx).toEqual([200, 240]);
    expect(updated.roverDestPx).toEqual([500, 480]);
    expect(updated.reducedMotionPref).toBe("reduce");
    expect(updated.theme).toBe("light");
  });
});
