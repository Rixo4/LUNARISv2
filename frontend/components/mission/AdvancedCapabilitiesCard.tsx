"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Cpu,
  Download,
  FileText,
  Layers,
  Loader2,
  Ruler,
  ShieldAlert,
} from "lucide-react";
import { AvailabilityBadge, Button, ErrorBanner, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type {
  HeightClearanceCheckResult,
  MissionCapabilitiesResponse,
  MissionComparisonResult,
  MissionReportBundle,
  TouchdownSimulationResult,
} from "@/types/lunaris";

export interface AdvancedCapabilitiesCardProps {
  analysisId: string | null;
  capabilitiesData: MissionCapabilitiesResponse | null | undefined;
  heightCheckResult: HeightClearanceCheckResult | null | undefined;
  isCheckingHeight: boolean;
  heightError?: string | null;
  onCheckHeightClearance: (underbodyM: number, useSyntheticFixture: boolean) => void;
  missionReport: MissionReportBundle | null | undefined;
  isFetchingReport: boolean;
  onFetchMissionReport: () => void;
  comparisonResult: MissionComparisonResult | null | undefined;
  simulationResult: TouchdownSimulationResult | null | undefined;
}

export function AdvancedCapabilitiesCard({
  analysisId,
  capabilitiesData,
  heightCheckResult,
  isCheckingHeight,
  heightError,
  onCheckHeightClearance,
  missionReport,
  isFetchingReport,
  onFetchMissionReport,
  comparisonResult,
  simulationResult,
}: AdvancedCapabilitiesCardProps) {
  const [expanded, setExpanded] = useState(true);
  const [showPresentation, setShowPresentation] = useState(false);
  const [underbodyM, setUnderbodyM] = useState(1.5);

  const entries = capabilitiesData?.capabilities?.entries ?? {};
  const entryList = Object.values(entries);

  const downloadReportJson = () => {
    if (!missionReport) return;
    const blob = new Blob([JSON.stringify(missionReport.report_json, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `lunaris_mission_report_${missionReport.analysis_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const downloadReportMarkdown = () => {
    if (!missionReport) return;
    const blob = new Blob([missionReport.report_markdown], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `lunaris_mission_report_${missionReport.analysis_id}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const baselineB = comparisonResult?.baseline_outcomes?.find((b) => b.method_id === "centre_point");
  const lunarisExact = comparisonResult?.baseline_outcomes?.find((b) => b.method_id === "lunaris_exact_footprint");

  return (
    <PanelCard>
      <SectionHeader
        title="Stage 06F/06G Advanced Evidence & Audit"
        subtitle={
          capabilitiesData
            ? `${capabilitiesData.capabilities.operational_count}/${capabilitiesData.capabilities.total_count} real capabilities active · G1-G7 NOT_PASSED`
            : "Capability registry & conditional clearance"
        }
        action={
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            aria-label="Toggle Advanced Capabilities"
          >
            {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>
        }
      />
      {expanded && (
        <div className="space-y-2.5 p-3 text-xs">
          {/* Honest 6-Capability Discovery Matrix */}
          {entryList.length > 0 && (
            <div className="space-y-1.5">
              {entryList.map((cap) => (
                <div
                  key={cap.capability_id}
                  className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2 text-[10px]"
                >
                  <div className="flex items-center justify-between gap-2 font-medium">
                    <span className="flex items-center gap-1">
                      <Cpu className="h-3 w-3 text-[var(--accent-primary)]" />
                      {cap.display_name}
                    </span>
                    <AvailabilityBadge status={cap.validation_status} />
                  </div>
                  <div className="mt-1 text-[var(--text-secondary)]">{cap.reason}</div>
                  {cap.missing_inputs.length > 0 && (
                    <div className="mt-1 text-[#E9C46A]">
                      <strong>Requires:</strong> {cap.missing_inputs.join("; ")}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Optional Stage 06F Height-Aware Underbody Clearance Screening */}
          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2 text-[10px]">
            <div className="mb-1 flex items-center justify-between font-medium text-[var(--text-primary)]">
              <span className="flex items-center gap-1">
                <Ruler className="h-3 w-3 text-[var(--accent-primary)]" />
                Height-Aware Underbody Screening
              </span>
              <span className="font-mono-tech text-[9px] text-[var(--text-secondary)]">Apollo 17 height_m=null</span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <label className="flex items-center gap-1 font-mono-tech">
                <span className="text-[var(--text-secondary)]">Clearance (m):</span>
                <input
                  type="number"
                  step={0.25}
                  min={0.2}
                  max={10}
                  value={underbodyM}
                  onChange={(e) => setUnderbodyM(Math.max(0.2, Number(e.target.value) || 1.5))}
                  className="w-14 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-0.5"
                />
              </label>
              <Button
                size="xs"
                variant="secondary"
                disabled={!analysisId || isCheckingHeight}
                onClick={() => onCheckHeightClearance(underbodyM, false)}
              >
                {isCheckingHeight ? <Loader2 className="h-3 w-3 animate-spin" /> : "Check Real Data"}
              </Button>
              <Button
                size="xs"
                variant="ghost"
                disabled={!analysisId || isCheckingHeight}
                onClick={() => onCheckHeightClearance(underbodyM, true)}
              >
                Synthetic Fixture
              </Button>
            </div>
            {heightError && <ErrorBanner title="Height Check Failed" detail={heightError} />}
            {heightCheckResult && (
              <div className="mt-1.5 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-1.5">
                <div className="flex items-center justify-between font-medium">
                  <span>{heightCheckResult.status}</span>
                  {heightCheckResult.is_synthetic && (
                    <span className="rounded bg-[#9275FF]/20 px-1 text-[#B8A4FF]">SYNTHETIC NON-LUNAR</span>
                  )}
                </div>
                <div className="mt-0.5 text-[var(--text-secondary)]">{heightCheckResult.reason}</div>
              </div>
            )}
          </div>

          {/* Comparative Presentation View & Report Generation (Tasks 20 & 21) */}
          <div className="flex flex-wrap gap-1.5">
            <Button
              size="xs"
              variant="secondary"
              disabled={!analysisId || isFetchingReport}
              onClick={onFetchMissionReport}
            >
              {isFetchingReport ? <Loader2 className="h-3 w-3 animate-spin" /> : <FileText className="h-3 w-3" />}
              Generate Mission Report
            </Button>
            <Button size="xs" variant="ghost" onClick={() => setShowPresentation((v) => !v)}>
              <Layers className="h-3 w-3" />
              {showPresentation ? "Hide Summary Takeaways" : "6-Point Findings"}
            </Button>
            {missionReport && (
              <>
                <Button size="xs" variant="ghost" onClick={downloadReportJson}>
                  <Download className="h-3 w-3" />
                  Report JSON
                </Button>
                <Button size="xs" variant="ghost" onClick={downloadReportMarkdown}>
                  <Download className="h-3 w-3" />
                  Report MD
                </Button>
              </>
            )}
          </div>

          {showPresentation && (
            <div className="space-y-1 rounded border border-[#42D9F5]/25 bg-[#42D9F5]/8 p-2 text-[10px]">
              <div className="font-semibold text-[var(--text-primary)]">
                Comparative Mission Findings (Evidence-Based, G1-G7 Pending)
              </div>
              <ol className="list-inside list-decimal space-y-0.5 text-[var(--text-secondary)]">
                <li>
                  <strong>Centre-Point False Acceptance:</strong>{" "}
                  {baselineB
                    ? `Baseline B accepted ${baselineB.nominal_accepted_positions} centers with ${baselineB.false_acceptance_against_mapped} mapped footprint violations.`
                    : "Single-pixel screening ignores lander hull/leg overhang."}
                </li>
                <li>
                  <strong>Exact SE(2) Footprint Guarantee:</strong>{" "}
                  {lunarisExact
                    ? `LUNARIS Exact recorded ${lunarisExact.false_acceptance_against_mapped} false acceptances against mapped boulders.`
                    : "Body + landing legs + horizontal buffer checked via exact Shapely polygons."}
                </li>
                <li>
                  <strong>Azimuth Sensitivity:</strong> Oriented rectangular/legged footprints alter obstacle clearance under yaw perturbations.
                </li>
                <li>
                  <strong>Touchdown Uncertainty Exposure:</strong>{" "}
                  {simulationResult
                    ? `Current active ${simulationResult.distribution.sampling_method} N=${simulationResult.finalist_sample_count} tracks P(H), P(U), and P(H ∪ U) cleanly.`
                    : "Larger σ shrinks minimum tail clearance and reveals border-adjacent P(U) spikes."}
                </li>
                <li>
                  <strong>Mission Requirements Shift Ranking:</strong> Stricter clearance margins or vehicle footprints reorder feasible sites without re-running YOLO26s-seg.
                </li>
                <li>
                  <strong>Honest Abstention:</strong> Unvalidated G1, null boulder heights, or &lt;3 px obstacles abstain cleanly (`INSUFFICIENT_EVIDENCE` / `UNSUPPORTED`).
                </li>
              </ol>
              <div className="mt-1 flex items-center gap-1 text-[9px] text-[#E9C46A]">
                <AlertTriangle className="h-3 w-3 shrink-0" />
                Apollo 17 demo is NOT independent held-out terrain (`G5 = NOT_PASSED`).
              </div>
            </div>
          )}

          {missionReport && (
            <div className="rounded border border-[var(--hazard-caution)]/40 bg-[var(--hazard-caution)]/10 p-2 text-[10px] text-[var(--status-amber-text)]">
              <ShieldAlert className="mr-1 inline h-3 w-3" />
              <strong>Decision-Support Summary Ready:</strong> Revision `{String(missionReport.report_json.provenance.revision_id ?? "")}`
              {" · "}is_flight_certified=`false` · Ready for ZIP export under `mission/mission_report.*`.
            </div>
          )}
        </div>
      )}
    </PanelCard>
  );
}
