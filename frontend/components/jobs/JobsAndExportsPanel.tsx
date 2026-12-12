"use client";

import React, { useEffect, useState } from "react";
import { Archive, Download, Loader2, Radio, RefreshCw, XOctagon } from "lucide-react";
import { AvailabilityBadge, Button, ErrorBanner, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import { lunarisApi } from "@/lib/api/client";
import { shortHash } from "@/lib/utilities/format";
import type { ExportListResponse, JobEventItem, JobStatusResponse } from "@/types/lunaris";

export function JobsAndExportsPanel({
  analysisId,
  activeJobId,
  jobStatus,
  jobEvents,
  exportsData,
  isCreatingExport,
  exportError,
  onCancelJob,
  onTriggerExport,
  onRefreshExports,
}: {
  analysisId: string | null;
  activeJobId: string | null;
  jobStatus?: JobStatusResponse;
  jobEvents: JobEventItem[];
  exportsData?: ExportListResponse;
  isCreatingExport: boolean;
  exportError?: string | null;
  onCancelJob: (jobId: string) => void;
  onTriggerExport: () => void;
  onRefreshExports: () => void;
}) {
  const [sseEvents, setSseEvents] = useState<JobEventItem[]>([]);
  const [sseState, setSseState] = useState<"idle" | "streaming" | "closed">("idle");

  // Stream live SSE events when an active non-terminal job_id is attached
  useEffect(() => {
    setSseEvents([]);
    if (!activeJobId || typeof EventSource === "undefined") {
      setSseState("idle");
      return;
    }
    const status = jobStatus?.status;
    if (status === "COMPLETED" || status === "SUCCEEDED" || status === "FAILED" || status === "CANCELLED") {
      setSseState("closed");
      return;
    }

    const url = lunarisApi.buildJobEventsSseUrl(activeJobId, 0);
    const es = new EventSource(url);
    setSseState("streaming");

    es.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data) as JobEventItem;
        setSseEvents((prev) => (prev.some((x) => x.seq === parsed.seq) ? prev : [...prev, parsed]));
      } catch {
        // Ignore heartbeat comments cleanly
      }
    };
    es.onerror = () => {
      setSseState("closed");
      es.close();
    };

    return () => {
      es.close();
    };
  }, [activeJobId, jobStatus?.status]);

  const combinedEvents = sseEvents.length > jobEvents.length ? sseEvents : jobEvents;
  const pct = Math.round((jobStatus?.progress_fraction ?? 0) * 100);
  const isTerminal =
    jobStatus?.status === "COMPLETED" ||
    jobStatus?.status === "SUCCEEDED" ||
    jobStatus?.status === "FAILED" ||
    jobStatus?.status === "CANCELLED";

  return (
    <div className="flex flex-col gap-3">
      {/* Background Processing & SSE Stream Monitor */}
      <PanelCard>
        <SectionHeader
          title="Background Processing & Job Stream"
          subtitle={
            activeJobId
              ? `${activeJobId} • ${sseState === "streaming" ? "SSE Live" : "Polling Sync"}`
              : "No active job currently attached"
          }
          action={
            sseState === "streaming" ? (
              <Radio className="h-4 w-4 animate-pulse text-[var(--accent-primary)]" />
            ) : undefined
          }
        />
        <div className="space-y-2.5 p-3 text-xs">
          {!activeJobId ? (
            <p className="text-[var(--text-secondary)]">
              Submit an AI inference job, human review revision, revision restore, or ZIP export bundle to inspect
              live phase progress.
            </p>
          ) : (
            <>
              <div className="flex items-center justify-between gap-2 font-mono-tech text-[11px]">
                <span>{jobStatus?.job_type ?? "PROCESSING"}</span>
                <AvailabilityBadge status={jobStatus?.status ?? "RUNNING"} />
              </div>

              <div className="h-[3px] w-full overflow-hidden rounded-full bg-[var(--bg-elevated)]">
                <div
                  className={`h-full transition-all ${
                    !isTerminal ? "lunaris-progress-live" : "bg-[var(--accent-primary)]"
                  }`}
                  style={{ width: `${Math.max(5, Math.min(100, pct))}%` }}
                />
              </div>

              <div className="flex items-center justify-between font-mono-tech text-[10px] text-[var(--text-secondary)]">
                <span>Phase: {jobStatus?.phase ?? "QUEUED"}</span>
                <span>{pct}%</span>
              </div>

              {!isTerminal && (
                <Button size="xs" variant="danger" onClick={() => onCancelJob(activeJobId)}>
                  <XOctagon className="h-3 w-3" />
                  Cancel Active Job
                </Button>
              )}

              {jobStatus?.error && <ErrorBanner title="Job Failed" detail={jobStatus.error} />}

              {combinedEvents.length > 0 && (
                <div className="max-h-32 space-y-1 overflow-y-auto rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2 font-mono-tech text-[10px]">
                  {combinedEvents.map((ev) => (
                    <div key={`${ev.seq}-${ev.phase}`} className="text-[var(--text-secondary)]">
                      <span className="text-[var(--accent-primary)]">[{ev.phase}]</span> {ev.message}
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </PanelCard>

      {/* Scientific Exports & SHA-256 Verified Bundles */}
      <PanelCard>
        <SectionHeader
          title="Scientific Export Bundles"
          subtitle="SHA-256 verified manifests, hazards, provenance & audit reports"
          action={<Archive className="h-4 w-4 text-[var(--accent-primary)]" />}
        />
        <div className="space-y-2.5 p-3 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="primary"
              disabled={!analysisId || isCreatingExport}
              onClick={onTriggerExport}
            >
              {isCreatingExport ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Archive className="h-3.5 w-3.5" />}
              {isCreatingExport ? "Packaging Export..." : "Generate Scientific Export"}
            </Button>
            <Button size="sm" variant="secondary" disabled={!analysisId} onClick={onRefreshExports}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </Button>
          </div>

          {exportError && <ErrorBanner title="Export Generation Failed" detail={exportError} />}

          {exportsData?.zip_available && exportsData.latest_zip && analysisId && (
            <div className="space-y-1.5 rounded border border-[#2a9d8f]/50 bg-[#2a9d8f]/12 p-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono-tech font-semibold text-[var(--text-primary)]">
                  LUNARIS_ANALYSIS.zip
                </span>
                <a
                  href={lunarisApi.buildExportZipDownloadUrl(analysisId)}
                  download="LUNARIS_ANALYSIS.zip"
                  className="inline-flex items-center gap-1 rounded-[4px] bg-[var(--accent-primary)] px-2.5 py-1 font-semibold text-white hover:brightness-110"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download ZIP
                </a>
              </div>
              <div className="font-mono-tech text-[10px] text-[var(--text-secondary)]">
                Size: {(exportsData.latest_zip.size_bytes / 1024).toFixed(1)} KiB • SHA-256:{" "}
                {shortHash(exportsData.latest_zip.sha256, 20)}
              </div>
            </div>
          )}

          {exportsData && exportsData.artifacts.length > 0 && (
            <div className="max-h-52 divide-y divide-[var(--border-subtle)]/40 overflow-y-auto rounded border border-[var(--border-subtle)] text-[11px]">
              {exportsData.artifacts.map((art) => (
                <div key={art.artifact_id} className="flex items-center justify-between gap-2 px-2.5 py-1.5">
                  <div className="min-w-0">
                    <div className="truncate font-mono-tech text-[var(--text-primary)]">{art.relative_name}</div>
                    <div className="font-mono-tech text-[10px] text-[var(--text-secondary)]">
                      {art.kind} • {shortHash(art.sha256, 12)}
                    </div>
                  </div>
                  <a
                    href={lunarisApi.buildArtifactDownloadUrl(art.artifact_id)}
                    target="_blank"
                    rel="noreferrer"
                    className="shrink-0 rounded border border-[var(--border-subtle)] px-2 py-0.5 font-mono-tech text-[10px] text-[var(--accent-primary)] hover:bg-[var(--bg-elevated)]"
                  >
                    Fetch
                  </a>
                </div>
              ))}
            </div>
          )}
        </div>
      </PanelCard>
    </div>
  );
}
