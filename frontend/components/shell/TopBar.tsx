"use client";

import React from "react";
import { Command, Loader2, Moon, PanelRight, ShieldAlert, Sun } from "lucide-react";
import { useAnalysesQuery, useDatasetMetadataQuery, useJobStatusQuery } from "@/hooks/useLunarisQueries";
import { cn } from "@/lib/utilities/cn";
import { type ExperienceLevel, useWorkspaceStore } from "@/stores/workspaceStore";

export function TopBar({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  const {
    activeDatasetId,
    activeAnalysisId,
    activeJobId,
    theme,
    toggleTheme,
    experienceLevel,
    setExperienceLevel,
    setCommandPaletteOpen,
    inspectorOpen,
    setInspectorOpen,
  } = useWorkspaceStore();

  const analyses = useAnalysesQuery();
  const activeDatasetQuery = useDatasetMetadataQuery(activeDatasetId);
  const jobStatus = useJobStatusQuery(activeJobId);
  const activeAnalysis = analyses.data?.find((a) => a.analysis_id === activeAnalysisId) ?? analyses.data?.[0];
  const rawDatasetLabel = activeDatasetQuery.data?.name || activeDatasetId;
  const friendlyDatasetLabel = rawDatasetLabel
    .replace(/^\d{6}_/, "")
    .replace(/_image$/i, "");
  const isPresent = experienceLevel === "presentation";
  const isPro = experienceLevel === "professional";
  const jobRunning =
    activeJobId &&
    jobStatus.data &&
    !["COMPLETED", "FAILED", "CANCELLED"].includes(String(jobStatus.data.status).toUpperCase());

  const levels: Array<{ id: ExperienceLevel; label: string }> = [
    { id: "guided", label: "Guided" },
    { id: "professional", label: "Professional" },
    { id: "presentation", label: "Present" },
  ];

  return (
    <header className="flex h-[46px] shrink-0 items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-4">
      <div className="flex min-w-0 items-center gap-2.5">
        <h1 className="font-display truncate text-[13.5px] font-semibold text-[var(--text-primary)]">
          {title}
        </h1>
        {subtitle && !isPresent && (
          <>
            <span className="text-[var(--text-muted)]">/</span>
            <span className="hidden truncate text-xs text-[var(--text-secondary)] sm:inline">{subtitle}</span>
          </>
        )}
        <span
          title={isPro ? `${activeDatasetId} · ${activeAnalysis?.active_revision_id ?? "rev_0000"}` : friendlyDatasetLabel}
          className="font-mono-tech hidden max-w-[240px] shrink-0 items-center truncate whitespace-nowrap rounded-full border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-2.5 py-0.5 text-[11px] text-[var(--accent-primary)] md:inline-flex"
        >
          {isPro
            ? `${friendlyDatasetLabel} · ${activeAnalysis?.active_revision_id ?? "rev_0000"}`
            : friendlyDatasetLabel}
        </span>
        {isPresent && (
          <span
            title="Provisional AI screening — not flight-certified"
            className="hidden shrink-0 items-center gap-1 rounded-full border border-amber-500/35 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-[var(--status-amber-text)] sm:inline-flex"
          >
            <ShieldAlert className="h-3 w-3" />
            Provisional AI
          </span>
        )}
        {jobRunning && (
          <span className="font-mono-tech inline-flex items-center gap-1.5 rounded-full border border-[var(--accent-secondary)]/50 bg-[var(--accent-secondary)]/12 px-2.5 py-0.5 text-[11px] text-[var(--accent-secondary)] shadow-[0_0_10px_rgba(129,140,248,0.3)]">
            <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-live)] lunaris-live-pulse" />
            <Loader2 className="h-3 w-3 animate-spin" />
            {String(jobStatus.data?.status)}
          </span>
        )}
      </div>

      <div className="flex shrink-0 items-center gap-2">
        {actions}
        <div
          role="group"
          aria-label="Experience level"
          className="hidden items-center rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-0.5 lg:inline-flex"
        >
          {levels.map((lv) => (
            <button
              key={lv.id}
              type="button"
              onClick={() => setExperienceLevel(lv.id)}
              className={cn(
                "rounded-[3px] border px-2 py-0.5 text-[11px] font-medium transition-colors duration-150",
                experienceLevel === lv.id
                  ? "border-[var(--border-strong)] bg-[var(--bg-elevated)] text-[var(--text-primary)]"
                  : "border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              )}
            >
              {lv.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={() => setCommandPaletteOpen(true)}
          title="Command Palette (Ctrl+K)"
          className="font-mono-tech inline-flex h-[26px] items-center gap-1.5 rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2 text-[11px] text-[var(--text-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
        >
          <Command className="h-3 w-3" />
          <span className="hidden sm:inline">⌘K</span>
        </button>

        <button
          type="button"
          onClick={toggleTheme}
          title={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
          aria-label="Toggle theme"
          className="inline-flex h-[26px] w-[26px] items-center justify-center rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
        >
          {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
        </button>

        <button
          type="button"
          onClick={() => setInspectorOpen(!inspectorOpen)}
          title={inspectorOpen ? "Close contextual inspector" : "Open contextual inspector"}
          aria-label="Toggle contextual inspector"
          className={cn(
            "inline-flex h-[26px] w-[26px] items-center justify-center rounded-[3px] border transition-colors duration-150",
            inspectorOpen
              ? "border-[var(--accent-primary)]/60 bg-[var(--accent-primary)]/15 text-[var(--accent-primary)]"
              : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          )}
        >
          <PanelRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </header>
  );
}
