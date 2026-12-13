"use client";

import React, { useMemo, useState } from "react";
import {
  CheckCircle2,
  FileArchive,
  FileJson,
  FileText,
  Filter,
  Search,
  ShieldCheck,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { JobsAndExportsPanel } from "@/components/jobs/JobsAndExportsPanel";
import { Button } from "@/components/ui/Primitives";
import { useActiveSession } from "@/hooks/useActiveSession";
import {
  useAnalysisDetailQuery,
  useCancelJobMutation,
  useCreateExportMutation,
  useExportsQuery,
  useHazardReportQuery,
  useHazardSummaryQuery,
  useJobEventsQuery,
  useJobStatusQuery,
  useLandingResultsQuery,
  useMissionReportMutation,
  useRoverResultsQuery,
  useSimulationResultsQuery,
} from "@/hooks/useLunarisQueries";
import { Download } from "lucide-react";
import { useWorkspaceStore } from "@/stores/workspaceStore";

type ReportCategory = "all" | "analysis" | "mission" | "exports";

export default function ReportsExportsPage() {
  const { effectiveAnalysisId, activeAnalysis } = useActiveSession();
  const isCompleted =
    activeAnalysis?.execution_state === "COMPLETED" ||
    activeAnalysis?.execution_state === "COMPLETED_WITH_LIMITATIONS";

  const { activeJobId, setActiveJobId } = useWorkspaceStore();

  const detail = useAnalysisDetailQuery(effectiveAnalysisId);
  const hazard = useHazardSummaryQuery(isCompleted ? effectiveAnalysisId : null);
  const hazardReport = useHazardReportQuery(isCompleted ? effectiveAnalysisId : null);
  const landing = useLandingResultsQuery(isCompleted ? effectiveAnalysisId : null);
  const rover = useRoverResultsQuery(isCompleted ? effectiveAnalysisId : null);
  const simulation = useSimulationResultsQuery(isCompleted ? effectiveAnalysisId : null);

  const jobStatus = useJobStatusQuery(activeJobId);
  const jobEvents = useJobEventsQuery(activeJobId);
  const exportsData = useExportsQuery(effectiveAnalysisId);
  const cancelJob = useCancelJobMutation();
  const createExport = useCreateExportMutation(effectiveAnalysisId);
  const missionReport = useMissionReportMutation(effectiveAnalysisId);

  const [category, setCategory] = useState<ReportCategory>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedDocId, setSelectedDocId] = useState<string>("scientific_hazard_report");

  const libraryItems = useMemo(() => {
    const items: Array<{
      id: string;
      category: Exclude<ReportCategory, "all">;
      title: string;
      subtitle: string;
      sha256: string | null;
      markdown?: string;
      payload: unknown;
    }> = [
      {
        id: "scientific_hazard_report",
        category: "analysis",
        title: "Scientific Hazard Assessment Report (11-Section)",
        subtitle: `Revision ${activeAnalysis?.active_revision_id ?? "—"} · h${activeAnalysis?.hazard_version ?? 0} · Traceable findings`,
        sha256: hazardReport.data?.report_sha256 ?? null,
        markdown: hazardReport.data?.report_markdown,
        payload: hazardReport.data?.report_json ?? { status: "Loading 11-section hazard report" },
      },
      {
        id: "analysis_manifest",
        category: "analysis",
        title: "Analysis Execution Manifest",
        subtitle: `${effectiveAnalysisId ?? "No analysis"} · ${detail.data?.inference_profile ?? "—"}`,
        sha256: null,
        payload: detail.data ?? { status: "No active analysis selected" },
      },
      {
        id: "hazard_summary",
        category: "analysis",
        title: "Hazard & Uncertainty Summary",
        subtitle: `Revision ${activeAnalysis?.active_revision_id ?? "—"} · v${activeAnalysis?.hazard_version ?? 0}`,
        sha256: null,
        payload: hazard.data ?? { status: "Hazard results unavailable" },
      },
      {
        id: "landing_report",
        category: "mission",
        title: "SE(2) Landing Optimization Deliverable",
        subtitle: `${landing.data?.results?.length ?? 0} run(s) recorded`,
        sha256: landing.data?.latest?.result_sha256 ?? null,
        payload: landing.data?.latest ?? { status: "No landing optimization run yet" },
      },
      {
        id: "rover_report",
        category: "mission",
        title: "Rover A* Navigation Deliverable",
        subtitle: `${rover.data?.results?.length ?? 0} run(s) recorded`,
        sha256: rover.data?.latest?.result_sha256 ?? null,
        payload: rover.data?.latest ?? { status: "No rover route computed yet" },
      },
      {
        id: "simulation_report",
        category: "mission",
        title: "Touchdown Dispersion Simulation Deliverable",
        subtitle: `${simulation.data?.results?.length ?? 0} run(s) recorded`,
        sha256: simulation.data?.latest?.result_sha256 ?? null,
        payload: simulation.data?.latest ?? { status: "No simulation run yet" },
      },
    ];

    if (missionReport.data) {
      items.push({
        id: "mission_bundle_report",
        category: "mission",
        title: "Unified Mission Intelligence Bundle",
        subtitle: "Generated on demand from active session",
        sha256: null,
        payload: missionReport.data,
      });
    }

    if (exportsData.data?.zip_available && exportsData.data.latest_zip) {
      items.push({
        id: "export_latest_zip",
        category: "exports",
        title: "Scientific Export Bundle · LUNARIS_ANALYSIS.zip",
        subtitle: `${(exportsData.data.latest_zip.size_bytes / 1024).toFixed(1)} KiB`,
        sha256: exportsData.data.latest_zip.sha256 ?? null,
        payload: exportsData.data,
      });
    }

    const q = searchQuery.trim().toLowerCase();
    return items.filter((it) => {
      if (category !== "all" && it.category !== category) return false;
      if (!q) return true;
      return (
        it.title.toLowerCase().includes(q) ||
        it.subtitle.toLowerCase().includes(q) ||
        (it.sha256 ?? "").toLowerCase().includes(q)
      );
    });
  }, [
    effectiveAnalysisId,
    detail.data,
    activeAnalysis,
    hazard.data,
    hazardReport.data,
    landing.data,
    rover.data,
    simulation.data,
    missionReport.data,
    exportsData.data,
    category,
    searchQuery,
  ]);

  const activeDoc =
    libraryItems.find((x) => x.id === selectedDocId) ?? libraryItems[0] ?? null;

  const exportCount = exportsData.data?.zip_available ? 1 : 0;

  return (
    <AppShell
      title="Reports & Exports"
      subtitle="Scientific Reports & Export Bundles"
      topBarActions={
        <Button
          size="xs"
          variant="secondary"
          disabled={!effectiveAnalysisId || missionReport.isPending}
          onClick={() =>
            missionReport.mutate(undefined, {
              onSuccess: () => setSelectedDocId("mission_bundle_report"),
            })
          }
        >
          {missionReport.isPending ? "Generating Bundle…" : "Generate Mission Report"}
        </Button>
      }
    >
      <div className="mx-auto max-w-[1440px] space-y-4">
        {/* Single-line Deliverable Summary Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2 font-mono-tech text-[11px] text-[var(--text-secondary)]">
          <div className="flex flex-wrap items-center gap-3">
            <span>
              Documents <strong className="text-[var(--accent-primary)]">{libraryItems.length}</strong>
            </span>
            <span className="text-[var(--text-muted)]">·</span>
            <span>
              Sealed ZIPs <strong className="text-[var(--text-primary)]">{exportCount}</strong>
            </span>
            <span className="text-[var(--text-muted)]">·</span>
            <span>
              Revision{" "}
              <strong className="text-[var(--text-primary)]">
                {activeAnalysis?.active_revision_id === "rev_0000_ai_baseline"
                  ? "AI Baseline v1"
                  : activeAnalysis?.active_revision_id ?? "—"}
              </strong>{" "}
              <span className="text-[var(--text-muted)]">(v{activeAnalysis?.hazard_version ?? 0})</span>
            </span>
          </div>
          <span
            title="SHA-256 checksums are generated and reported by the backend; not recomputed in the browser."
            className="text-[10px] text-[var(--text-muted)]"
          >
            Server SHA-256 manifest
          </span>
        </div>

        {/* Grouped Library + Preview + Jobs & Export Generator */}
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Left: Searchable Deliverable Library */}
          <div className="lg:col-span-5 space-y-4">
            <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-display text-sm font-semibold text-[var(--text-primary)]">
                  Deliverable Library
                </h2>
                <div className="inline-flex items-center gap-1 text-[11px] text-[var(--text-secondary)]">
                  <Filter className="h-3 w-3" />
                  Filter
                </div>
              </div>

              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[var(--text-muted)]" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search reports, exports, or SHA-256…"
                  className="w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] py-1.5 pl-8 pr-3 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
                />
              </div>

              <div className="flex flex-wrap gap-1.5">
                {(
                  [
                    { id: "all", label: "All" },
                    { id: "analysis", label: "Analysis & Hazard" },
                    { id: "mission", label: "Mission & Sim" },
                    { id: "exports", label: "ZIP Exports" },
                  ] as const
                ).map((cat) => (
                  <button
                    key={cat.id}
                    type="button"
                    onClick={() => setCategory(cat.id)}
                    className={`rounded-[3px] border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                      category === cat.id
                        ? "border-[var(--accent-primary)]/60 bg-[var(--accent-primary)]/15 text-[var(--accent-primary)]"
                        : "border-[var(--border-subtle)] bg-[var(--bg-well)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {cat.label}
                  </button>
                ))}
              </div>

              <div className="max-h-[360px] space-y-1.5 overflow-y-auto pr-1">
                {libraryItems.map((item) => {
                  const selected = activeDoc?.id === item.id;
                  const Icon =
                    item.category === "exports"
                      ? FileArchive
                      : item.category === "mission"
                        ? FileText
                        : FileJson;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setSelectedDocId(item.id)}
                      className={`w-full rounded-[4px] border p-2.5 text-left transition-colors ${
                        selected
                          ? "border-[var(--accent-primary)]/60 border-l-2 border-l-[var(--accent-primary)] bg-[var(--accent-primary)]/10"
                          : "border-[var(--border-subtle)] bg-[var(--bg-well)] hover:border-[var(--border-strong)]"
                      }`}
                    >
                      <div className="flex items-start gap-2.5">
                        <Icon className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent-primary)]" />
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-xs font-medium text-[var(--text-primary)]">
                            {item.title}
                          </div>
                          <div className="truncate text-[11px] text-[var(--text-secondary)]">
                            {item.subtitle}
                          </div>
                          {item.sha256 && (
                            <div className="mt-1 truncate font-mono-tech text-[10px] text-[var(--status-green-text)]">
                              SHA-256: {item.sha256.slice(0, 16)}…
                            </div>
                          )}
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            <JobsAndExportsPanel
              analysisId={effectiveAnalysisId}
              activeJobId={activeJobId}
              jobStatus={jobStatus.data}
              jobEvents={jobEvents.data ?? []}
              exportsData={exportsData.data}
              isCreatingExport={createExport.isPending}
              exportError={createExport.error instanceof Error ? createExport.error.message : null}
              onCancelJob={(jid) => cancelJob.mutate(jid)}
              onTriggerExport={() =>
                createExport.mutate(undefined, {
                  onSuccess: (res) => {
                    if (res?.job_id) setActiveJobId(res.job_id);
                  },
                })
              }
              onRefreshExports={() => exportsData.refetch()}
            />
          </div>

          {/* Right: Structured Document Preview & Provenance */}
          <div className="lg:col-span-7">
            <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-subtle)] pb-3">
                <div>
                  <h2 className="font-display text-base font-semibold text-[var(--text-primary)]">
                    {activeDoc?.title ?? "Deliverable Preview"}
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    {activeDoc?.subtitle ?? "Select a deliverable on the left to inspect its payload."}
                  </p>
                </div>
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-mono-tech text-[10px] ${
                    activeDoc?.sha256
                      ? "bg-emerald-500/15 text-[var(--status-green-text)]"
                      : "bg-[var(--bg-elevated)] text-[var(--text-secondary)]"
                  }`}
                >
                  {activeDoc?.sha256 ? (
                    <>
                      <ShieldCheck className="h-3 w-3" />
                      Server SHA-256 Recorded
                    </>
                  ) : (
                    <>
                      <CheckCircle2 className="h-3 w-3" />
                      Live Session Payload
                    </>
                  )}
                </span>
              </div>

              {activeDoc?.sha256 && (
                <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-3 py-2 font-mono-tech text-[11px] text-[var(--text-secondary)]">
                  <span className="text-[var(--text-muted)]">SHA-256: </span>
                  <span className="break-all text-[var(--text-primary)]">{activeDoc.sha256}</span>
                </div>
              )}

              {activeDoc?.markdown ? (
                <div className="space-y-3">
                  <div className="flex justify-end gap-2">
                    <Button
                      size="xs"
                      variant="secondary"
                      onClick={() => {
                        const blob = new Blob([activeDoc.markdown!], { type: "text/markdown" });
                        const url = URL.createObjectURL(blob);
                        const a = document.createElement("a");
                        a.href = url;
                        a.download = `lunaris_hazard_report_${effectiveAnalysisId ?? "session"}.md`;
                        a.click();
                        URL.revokeObjectURL(url);
                      }}
                    >
                      <Download className="h-3 w-3" />
                      Download .md
                    </Button>
                  </div>
                  <pre className="max-h-[540px] overflow-auto whitespace-pre-wrap rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] p-4 font-mono-tech text-[11px] leading-relaxed text-[var(--text-primary)]">
                    {activeDoc.markdown}
                  </pre>
                </div>
              ) : (
                <pre className="max-h-[540px] overflow-auto rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] p-4 font-mono-tech text-[11px] leading-relaxed text-[var(--text-primary)]">
                  {JSON.stringify(activeDoc?.payload ?? {}, null, 2)}
                </pre>
              )}
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
