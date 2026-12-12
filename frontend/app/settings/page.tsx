"use client";

import React from "react";
import {
  Accessibility,
  Cpu,
  Eye,
  Keyboard,
  Moon,
  Palette,
  Presentation,
  RotateCcw,
  Sparkles,
  Sun,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { Button, MetricRow, StatTile } from "@/components/ui/Primitives";
import { useHealthQuery, useModelsQuery, useReadinessQuery } from "@/hooks/useLunarisQueries";
import {
  type ExperienceLevel,
  type ReducedMotionPref,
  useWorkspaceStore,
} from "@/stores/workspaceStore";

const EXPERIENCE_OPTIONS: Array<{
  id: ExperienceLevel;
  title: string;
  desc: string;
}> = [
  {
    id: "guided",
    title: "Guided",
    desc: "Step-by-step walkthrough & contextual guidance for first-time reviewers and judges.",
  },
  {
    id: "professional",
    title: "Professional",
    desc: "Full analytical & mission-planning controls without overlay distractions.",
  },
  {
    id: "presentation",
    title: "Presentation",
    desc: "10-scene STARFORGE finals showcase using cached Apollo 17 scientific deliverables.",
  },
];

export default function SettingsPage() {
  const {
    theme,
    setTheme,
    experienceLevel,
    setExperienceLevel,
    reducedMotionPref,
    setReducedMotionPref,
    selectedModelId,
    selectedInferenceProfile,
    selectedExecutionMode,
    setModelAndProfile,
    boulderFilters,
    updateBoulderFilters,
    startGuidedDemo,
    setPresentationMode,
    resetWorkspacePreferences,
  } = useWorkspaceStore();

  const health = useHealthQuery();
  const readiness = useReadinessQuery();
  const models = useModelsQuery();

  return (
    <AppShell title="Settings" subtitle="Appearance, Experience, Visualization & Accessibility">
      <div className="mx-auto max-w-5xl space-y-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <StatTile label="Theme" value={theme === "dark" ? "Obsidian Dark" : "Precision Light"} />
          <StatTile label="Experience Level" value={experienceLevel} tone="cyan" />
          <StatTile
            label="Backend Status"
            value={health.data?.status === "ok" || health.data?.status === "healthy" ? "Operational" : "Checking"}
            tone="green"
          />
        </div>

        {/* 1. Appearance */}
        <section className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-4">
          <div className="flex items-center gap-2">
            <Palette className="h-4 w-4 text-[var(--accent-primary)]" />
            <h2 className="font-display text-sm font-semibold text-[var(--text-primary)]">
              1. Appearance &amp; Shell Layout
            </h2>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <button
              type="button"
              onClick={() => setTheme("dark")}
              className={`flex items-center gap-3 rounded-[4px] border p-3.5 text-left transition-colors ${
                theme === "dark"
                  ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/10"
                  : "border-[var(--border-subtle)] bg-[var(--bg-well)] hover:border-[var(--border-strong)]"
              }`}
            >
              <div className="flex h-10 w-12 shrink-0 items-center justify-center rounded-[4px] border border-slate-700 bg-[#080a0f] text-[#65d9f0]">
                <Moon className="h-4 w-4" />
              </div>
              <div>
                <div className="text-xs font-semibold text-[var(--text-primary)]">Obsidian Dark</div>
                <div className="font-mono-tech text-[10px] text-[var(--text-secondary)]">
                  #080A0F canvas · #65D9F0 telemetry
                </div>
              </div>
            </button>

            <button
              type="button"
              onClick={() => setTheme("light")}
              className={`flex items-center gap-3 rounded-[4px] border p-3.5 text-left transition-colors ${
                theme === "light"
                  ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/10"
                  : "border-[var(--border-subtle)] bg-[var(--bg-well)] hover:border-[var(--border-strong)]"
              }`}
            >
              <div className="flex h-10 w-12 shrink-0 items-center justify-center rounded-[4px] border border-slate-300 bg-[#f5f7fa] text-[#0284c7]">
                <Sun className="h-4 w-4" />
              </div>
              <div>
                <div className="text-xs font-semibold text-[var(--text-primary)]">Precision Light</div>
                <div className="font-mono-tech text-[10px] text-[var(--text-secondary)]">
                  #F5F7FA canvas · high-contrast print clarity
                </div>
              </div>
            </button>
          </div>
        </section>

        {/* 2. Experience */}
        <section className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[var(--accent-primary)]" />
              <h2 className="font-display text-sm font-semibold text-[var(--text-primary)]">
                2. Experience Mode
              </h2>
            </div>
            <div className="flex gap-2">
              <Button size="xs" variant="secondary" onClick={() => startGuidedDemo()}>
                Start Guided Tour
              </Button>
              <Button size="xs" variant="primary" onClick={() => setPresentationMode(true)}>
                <Presentation className="h-3.5 w-3.5" />
                Enter Presentation
              </Button>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            {EXPERIENCE_OPTIONS.map((opt) => {
              const active = experienceLevel === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => {
                    setExperienceLevel(opt.id);
                    if (opt.id === "presentation") setPresentationMode(true);
                  }}
                  className={`rounded-[4px] border p-3.5 text-left transition-colors ${
                    active
                      ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/10"
                      : "border-[var(--border-subtle)] bg-[var(--bg-well)] hover:border-[var(--border-strong)]"
                  }`}
                >
                  <div className="text-xs font-semibold text-[var(--text-primary)]">{opt.title}</div>
                  <p className="mt-1 text-[11px] leading-relaxed text-[var(--text-secondary)]">{opt.desc}</p>
                </button>
              );
            })}
          </div>
        </section>

        {/* 3. Visualization & Inference Defaults */}
        <section className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-4">
          <div className="flex items-center gap-2">
            <Eye className="h-4 w-4 text-[var(--accent-primary)]" />
            <h2 className="font-display text-sm font-semibold text-[var(--text-primary)]">
              3. Visualization &amp; Detection Defaults
            </h2>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block text-xs">
              <span className="text-[var(--text-secondary)]">Default Inference Profile</span>
              <select
                value={selectedInferenceProfile}
                onChange={(e) =>
                  setModelAndProfile(
                    selectedModelId,
                    e.target.value as "quick_scan" | "regional_scan" | "precision_scan",
                    selectedExecutionMode
                  )
                }
                className="mt-1 w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-2 text-xs"
              >
                <option value="quick_scan">Quick Scan (Standard YOLO)</option>
                <option value="regional_scan">Regional Scan (Overlapping Native Tiled)</option>
                <option value="precision_scan">Precision Scan (Adaptive Multiscale)</option>
              </select>
            </label>

            <div className="flex flex-col justify-end gap-2 text-xs text-[var(--text-secondary)]">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={boulderFilters.showPolygons}
                  onChange={(e) => updateBoulderFilters({ showPolygons: e.target.checked })}
                />
                Show boulder polygons on 2D canvases
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={boulderFilters.showCentroids}
                  onChange={(e) => updateBoulderFilters({ showCentroids: e.target.checked })}
                />
                Show boulder centroid markers
              </label>
            </div>
          </div>
        </section>

        {/* 4. Accessibility & Keyboard Shortcuts */}
        <section className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-4">
          <div className="flex items-center gap-2">
            <Accessibility className="h-4 w-4 text-[var(--accent-primary)]" />
            <h2 className="font-display text-sm font-semibold text-[var(--text-primary)]">
              4. Accessibility &amp; Keyboard Shortcuts
            </h2>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block text-xs">
              <span className="text-[var(--text-secondary)]">Motion Preference</span>
              <select
                value={reducedMotionPref}
                onChange={(e) => setReducedMotionPref(e.target.value as ReducedMotionPref)}
                className="mt-1 w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-2 text-xs"
              >
                <option value="system">System Preference (prefers-reduced-motion)</option>
                <option value="reduce">Always Reduce Motion</option>
                <option value="normal">Full Motion</option>
              </select>
            </label>

            <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] p-3 text-xs">
              <div className="mb-2 flex items-center gap-1.5 font-medium text-[var(--text-primary)]">
                <Keyboard className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                Shortcuts
              </div>
              <div className="space-y-1 font-mono-tech text-[11px] text-[var(--text-secondary)]">
                <div className="flex justify-between">
                  <span>Command Palette</span>
                  <span className="text-[var(--text-primary)]">Ctrl / Cmd + K</span>
                </div>
                <div className="flex justify-between">
                  <span>Presentation Next / Prev</span>
                  <span className="text-[var(--text-primary)]">← / →</span>
                </div>
                <div className="flex justify-between">
                  <span>Exit Presentation</span>
                  <span className="text-[var(--text-primary)]">Esc</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 5. System Information (Read-Only) */}
        <section className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-[var(--accent-primary)]" />
              <h2 className="font-display text-sm font-semibold text-[var(--text-primary)]">
                5. Local Scientific Environment (Read-Only)
              </h2>
            </div>
            <Button size="xs" variant="secondary" onClick={resetWorkspacePreferences}>
              <RotateCcw className="h-3 w-3" />
              Reset Interface Preferences
            </Button>
          </div>
          <MetricRow label="Lunar Reference Frame" value="IAU_2015:30100 (R = 1,737,400 m)" />
          <MetricRow label="Active Detector" value={models.data?.[0]?.model_id ?? "lunaris-v3-exp-c-yolo26s-seg"} />
          <MetricRow
            label="Gate G1 Status"
            value={readiness.data?.g1_detector_passed ? "PASSED" : "NOT_PASSED (Provisional)"}
          />
          <MetricRow
            label="Gate G2 Status"
            value={readiness.data?.g2_scientific_release_passed ? "PASSED" : "PENDING"}
          />
          <MetricRow label="Offline Network Mode" value="Localhost Only (Zero External Requests)" />
        </section>
      </div>
    </AppShell>
  );
}
