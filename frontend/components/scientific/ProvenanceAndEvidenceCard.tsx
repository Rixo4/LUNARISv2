"use client";

import React from "react";
import { CheckCircle2, HelpCircle, ShieldAlert } from "lucide-react";
import { AvailabilityBadge, MetricRow, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import { shortHash } from "@/lib/utilities/format";
import type { AnalysisDetailResponse, DatasetMetadataResponse, ModelDetailResponse } from "@/types/lunaris";

export function ProvenanceAndEvidenceCard({
  analysis,
  dataset,
  model,
  boulderCount,
  evidenceSummary,
}: {
  analysis?: AnalysisDetailResponse;
  dataset?: DatasetMetadataResponse;
  model?: ModelDetailResponse;
  boulderCount: number;
  evidenceSummary?: Record<string, unknown>;
}) {
  const manifest = (analysis?.manifest ?? {}) as Record<string, unknown>;
  const rawCapabilities = (manifest.capabilities ?? {}) as Record<string, unknown>;
  const capEntries: Array<[string, unknown]> = (() => {
    const nested = rawCapabilities.entries;
    if (Array.isArray(nested)) {
      return nested
        .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === "object"))
        .map((item) => [
          String(item.capability_id ?? item.name ?? item.module ?? "capability"),
          item.status ?? item,
        ]);
    }
    if (nested && typeof nested === "object") {
      return Object.entries(nested as Record<string, unknown>);
    }
    return Object.entries(rawCapabilities).filter(([k]) => k !== "execution_mode");
  })();
  const detectorInfo = (manifest.perception ?? {}) as Record<string, unknown>;
  const aiRuns = (detectorInfo.ai_inference_runs as number | undefined) ?? undefined;

  return (
    <div className="flex flex-col gap-3">
      <PanelCard>
        <SectionHeader
          title="Scientific Status & Provenance"
          subtitle="Working fallback detector vs locked release gates"
        />
        <div className="p-3">
          <MetricRow label="Active Analysis ID" value={analysis?.analysis_id ?? "None"} />
          <MetricRow label="Execution Mode" value={analysis?.execution_mode ?? "N/A"} />
          <MetricRow label="Execution State" value={analysis?.execution_state ?? "N/A"} />
          <MetricRow label="Active Revision" value={analysis?.active_revision_id ?? "rev_0000_ai_baseline"} />
          <MetricRow label="Hazard Version" value={analysis ? `h${analysis.hazard_version}` : "N/A"} />
          <MetricRow label="Detector Model" value={analysis?.model_id ?? model?.model_id ?? "EXP-C"} />
          <MetricRow
            label="Checkpoint SHA-256"
            value={shortHash(
              (detectorInfo.checkpoint_sha256 as string | undefined) ?? model?.checkpoint_sha256,
              16
            )}
          />
          <MetricRow label="Inference Profile" value={analysis?.inference_profile ?? "N/A"} />
          <MetricRow
            label="AI Executions"
            value={aiRuns === 0 ? "0 (Cached / Reused Detections)" : aiRuns !== undefined ? `${aiRuns} (Live Inference)` : "Pending"}
          />
          <MetricRow label="Active Mapped Boulders" value={String(boulderCount)} />
          <MetricRow
            label="Dataset Resolution"
            value={dataset?.gsd_m_per_px ? `${dataset.gsd_m_per_px} m/px (${dataset.tier})` : "Unavailable"}
          />
          <MetricRow label="Stage 02 G1 Gate" value={model?.g1_status ?? "NOT_PASSED (Provisional)"} />
          <MetricRow label="Stage 03 G2 Gate" value="NOT_PASSED" />
        </div>
      </PanelCard>

      <PanelCard>
        <SectionHeader title="Capability Matrix" subtitle="Backend reported availability per module" />
        <div className="space-y-1.5 p-3 text-xs">
          {capEntries.length === 0 ? (
            <p className="text-[var(--text-secondary)]">
              Run or select an analysis to inspect backend capability statuses.
            </p>
          ) : (
            capEntries.map(([k, v]) => {
              const statusVal =
                typeof v === "string"
                  ? v
                  : typeof v === "object" && v !== null && "status" in v
                    ? String((v as Record<string, unknown>).status)
                    : "AVAILABLE";
              return (
                <div key={k} className="flex items-center justify-between gap-2 border-b border-[var(--border-subtle)]/40 py-1 last:border-b-0">
                  <span className="capitalize text-[var(--text-secondary)]">{k.replace(/_/g, " ")}</span>
                  <AvailabilityBadge status={statusVal} />
                </div>
              );
            })
          )}
        </div>
      </PanelCard>

      {evidenceSummary && Object.keys(evidenceSummary).length > 0 && (
        <PanelCard>
          <SectionHeader title="Evidence Integrity Notes" />
          <div className="space-y-2 p-3 text-[11px] text-[var(--text-secondary)]">
            <div className="flex items-center gap-1.5 text-[var(--text-primary)]">
              {model?.scientifically_optimized ? (
                <CheckCircle2 className="h-3.5 w-3.5 text-[#5ad4c4]" />
              ) : (
                <ShieldAlert className="h-3.5 w-3.5 text-[#f2d27f]" />
              )}
              <span>
                {model?.scientifically_optimized
                  ? "Model validated for G1."
                  : "EXP-C is provisional; G1/G2 unpassed."}
              </span>
            </div>
            <div className="flex items-start gap-1.5">
              <HelpCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--accent-primary)]" />
              <span>
                Macro terrain DEM (2.0 m/px) supports broad slope screening only and does not resolve
                individual sub-2m boulder vertical heights.
              </span>
            </div>
          </div>
        </PanelCard>
      )}
    </div>
  );
}
