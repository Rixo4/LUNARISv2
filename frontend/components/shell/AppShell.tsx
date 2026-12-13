"use client";

import React, { useEffect, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { motion } from "motion/react";
import { CommandPalette, type PaletteCommand } from "@/components/command/CommandPalette";
import { KeyboardShortcutsModal } from "@/components/command/KeyboardShortcutsModal";
import { GuidedExperienceBar } from "@/components/demo/GuidedExperienceBar";
import { PresentationShowcase } from "@/components/demo/PresentationShowcase";
import { InspectorDrawer } from "@/components/shell/InspectorDrawer";
import { SidebarNav } from "@/components/shell/SidebarNav";
import { SpaceStarfield } from "@/components/shell/SpaceStarfield";
import { TopBar } from "@/components/shell/TopBar";
import { PRIMARY_NAV_ITEMS } from "@/components/shell/navConfig";
import { useWorkspaceStore } from "@/stores/workspaceStore";

export function AppShell({
  title,
  subtitle,
  topBarActions,
  inspectorTitle = "Contextual Inspector",
  inspectorSubtitle,
  inspectorContent,
  noPadding = false,
  children,
}: {
  title: string;
  subtitle?: string;
  topBarActions?: React.ReactNode;
  inspectorTitle?: string;
  inspectorSubtitle?: string;
  inspectorContent?: React.ReactNode;
  noPadding?: boolean;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const {
    theme,
    toggleTheme,
    reducedMotionPref,
    setReducedMotionPref,
    experienceLevel,
    setExperienceLevel,
    setPresentationMode,
    commandPaletteOpen,
    setCommandPaletteOpen,
    inspectorOpen,
    setInspectorOpen,
  } = useWorkspaceStore();
  const [shortcutsOpen, setShortcutsOpen] = useState(false);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.setAttribute("data-reduced-motion", reducedMotionPref);
  }, [reducedMotionPref]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandPaletteOpen(!commandPaletteOpen);
        return;
      }
      if (e.key === "Escape" && shortcutsOpen) {
        setShortcutsOpen(false);
        return;
      }
      const target = e.target as HTMLElement | null;
      const inEditable =
        target != null &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable);
      if (!inEditable && !e.ctrlKey && !e.metaKey && !e.altKey && e.key === "?") {
        e.preventDefault();
        setShortcutsOpen((v) => !v);
      }
    };
    const onOpenShortcuts = () => setShortcutsOpen(true);
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("lunaris:open-shortcuts", onOpenShortcuts);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("lunaris:open-shortcuts", onOpenShortcuts);
    };
  }, [commandPaletteOpen, setCommandPaletteOpen, shortcutsOpen]);

  const commands = useMemo<PaletteCommand[]>(() => {
    const navCmds: PaletteCommand[] = PRIMARY_NAV_ITEMS.map((item) => ({
      id: `nav:${item.id}`,
      label: `Go to ${item.label}`,
      category: "Navigation",
      keywords: item.description,
      run: () => router.push(item.href),
    }));
    return [
      ...navCmds,
      {
        id: "nav:legacy-workspace",
        label: "Open Legacy Unified Workspace",
        category: "Navigation",
        keywords: "workspace fallback",
        run: () => router.push("/workspace"),
      },
      {
        id: "explorer:global",
        label: "Explorer: Global Lunar Globe",
        category: "Explorer",
        run: () => router.push("/explorer?mode=global"),
      },
      {
        id: "explorer:2d",
        label: "Explorer: Regional 2D Orthomosaic",
        category: "Explorer",
        run: () => router.push("/explorer?mode=regional2d"),
      },
      {
        id: "explorer:3d",
        label: "Explorer: 3D DEM Terrain",
        category: "Explorer",
        run: () => router.push("/explorer?mode=terrain3d"),
      },
      {
        id: "pref:theme",
        label: `Switch to ${theme === "dark" ? "Light" : "Dark"} Theme`,
        category: "Appearance",
        run: toggleTheme,
      },
      {
        id: "pref:motion",
        label: reducedMotionPref === "reduce" ? "Enable Full Motion" : "Enable Reduced Motion",
        category: "Accessibility",
        run: () => setReducedMotionPref(reducedMotionPref === "reduce" ? "normal" : "reduce"),
      },
      {
        id: "help:shortcuts",
        label: "Keyboard Shortcuts",
        category: "Help",
        keywords: "keys hotkeys ? shortcuts",
        run: () => setShortcutsOpen(true),
      },
      {
        id: "mode:guided",
        label: "Switch to Guided Experience",
        category: "Experience",
        run: () => {
          setPresentationMode(false);
          setExperienceLevel("guided");
        },
      },
      {
        id: "mode:professional",
        label: "Switch to Professional Experience",
        category: "Experience",
        run: () => {
          setPresentationMode(false);
          setExperienceLevel("professional");
        },
      },
      {
        id: "mode:presentation",
        label: "Enter 10-Scene Presentation Mode",
        category: "Experience",
        run: () => {
          setExperienceLevel("presentation");
          setPresentationMode(true);
        },
      },
    ];
  }, [router, theme, toggleTheme, reducedMotionPref, setReducedMotionPref, setExperienceLevel, setPresentationMode]);

  return (
    <div
      className={
        experienceLevel === "presentation"
          ? "presentation-mode relative flex h-screen w-screen overflow-hidden bg-[var(--bg-canvas)] text-[var(--text-primary)]"
          : "relative flex h-screen w-screen overflow-hidden bg-[var(--bg-canvas)] text-[var(--text-primary)]"
      }
    >
      <SpaceStarfield />
      <SidebarNav />
      <div className="relative z-10 flex min-w-0 flex-1 flex-col overflow-hidden">
        <TopBar title={title} subtitle={subtitle} actions={topBarActions} />
        <GuidedExperienceBar />
        <div className="flex min-h-0 flex-1 overflow-hidden">
          <main className={noPadding ? "relative min-w-0 flex-1 overflow-hidden" : "min-w-0 flex-1 overflow-y-auto p-4"}>
            {reducedMotionPref === "reduce" || noPadding ? (
              children
            ) : (
              <motion.div
                key={pathname}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.16, ease: "easeOut" }}
              >
                {children}
              </motion.div>
            )}
          </main>
          <InspectorDrawer
            open={inspectorOpen && Boolean(inspectorContent)}
            title={inspectorTitle}
            subtitle={inspectorSubtitle}
            onClose={() => setInspectorOpen(false)}
          >
            {inspectorContent}
          </InspectorDrawer>
        </div>
      </div>
      <PresentationShowcase />
      <CommandPalette
        open={commandPaletteOpen}
        commands={commands}
        reducedMotion={reducedMotionPref === "reduce"}
        onClose={() => setCommandPaletteOpen(false)}
      />
      <KeyboardShortcutsModal open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} />
    </div>
  );
}
