"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  HelpCircle,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { AdvancedCapabilitiesCard } from "@/components/mission/AdvancedCapabilitiesCard";
import { EvidenceDashboardPanel } from "@/components/scientific/EvidenceDashboardPanel";
import { PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type { EvidenceBucketItem, HazardIntelligenceSynthesis } from "@/lib/hazards/hazardIntelligenceModel";
import type { ExperienceLevel } from "@/stores/workspaceStore";
import type {
  AnalysisDetailResponse,
  DatasetMetadataResponse,
  EvidenceDashboardResponse,
  HeightClearanceCheckResult,
  MissionCapabilitiesResponse,
  MissionComparisonResult,
  MissionReportBundle,
  ModelDetailResponse,
  ModelSummaryResponse,
  SpatialBoulderFeature,
  TouchdownSimulationResult,
} from "@/types/lunaris";

function BucketCard({
  title,
  subtitle,
  items,
  icon,
  toneClass,
}: {
  title: string;
  subtitle: string;
  items: EvidenceBucketItem[];
  icon: React.ReactNode;
  toneClass: string;
}) {
  return (
    <PanelCard>
      <SectionHeader title={title} subtitle={subtitle} action={icon} />
      <div className="space-y-2 p-3 text-xs">
        {items.length === 0 ? (
          <div className="text-[var(--text-muted)]">None recorded in this category.</div>
        ) : (
          items.map((item) => (
            <div key={item.id} className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-[var(--text-primary)]">{item.title}</span>
                <span className={`rounded-[3px] border px-1.5 py-0.5 font-mono-tech text-[10px] ${toneClass}`}>
                  {item.statusLabel}
                </span>
              </div>
              <p className="mt-1 text-[11px] leading-snug text-[var(--text-secondary)]">{item.summary}</p>
              <div className="mt-1 font-mono-tech text-[10px] text-[var(--text-muted)]">{item.provenance}</div>
            </div>
          ))
        )}
      </div>
    </PanelCard>
  );
}

export function ScientificEvidenceView({
  analysisId,
  synthesis,
  experienceLevel,
  analysis,
  dataset,
  modelDetail,
  modelsList,
  boulders,
  evidenceSummary,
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
  theme,
}: {
  analysisId: string | null;
  synthesis: HazardIntelligenceSynthesis;
  experienceLevel: ExperienceLevel;
  analysis?: AnalysisDetailResponse;
  dataset?: DatasetMetadataResponse;
  modelDetail?: ModelDetailResponse;
  modelsList: ModelSummaryResponse[];
  boulders: SpatialBoulderFeature[];
  evidenceSummary?: EvidenceDashboardResponse;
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
  theme: "dark" | "light";
}) {
  // Professional opens technical registries by default; Guided starts concise & expandable
  const [techExpanded, setTechExpanded] = useState<boolean>(experienceLevel === "professional");
  const { evidence } = synthesis;

  return (
    <div className="space-y-4">
      {/* Default 5-Bucket Presentation */}
      <div className="grid gap-4 lg:grid-cols-2">
        <BucketCard
          title="1. Available Evidence"
          subtitle="Observed data registered to this session"
          items={evidence.available}
          icon={<CheckCircle2 className="h-4 w-4 text-[var(--status-green-text)]" />}
          toneClass="border-[var(--hazard-low)]/40 bg-[var(--hazard-low)]/10 text-[var(--status-green-text)]"
        />
        <BucketCard
          title="2. Limited Evidence"
          subtitle="Usable with documented scale or model caveats"
          items={evidence.limited}
          icon={<AlertTriangle className="h-4 w-4 text-[var(--status-amber-text)]" />}
          toneClass="border-[var(--hazard-caution)]/40 bg-[var(--hazard-caution)]/10 text-[var(--status-amber-text)]"
        />
        <BucketCard
          title="3. Missing Evidence"
          subtitle="Absent inputs never fabricated (preserved null)"
          items={evidence.missing}
          icon={<HelpCircle className="h-4 w-4 text-[var(--status-amber-text)]" />}
          toneClass="border-[var(--hazard-caution)]/40 bg-[var(--hazard-caution)]/10 text-[var(--status-amber-text)]"
        />
        <BucketCard
          title="4. Pending Validation"
          subtitle="Independent release gates awaiting evidence"
          items={evidence.pendingValidation}
          icon={<Clock className="h-4 w-4 text-[var(--status-red-text)]" />}
          toneClass="border-[var(--hazard-high)]/40 bg-[var(--hazard-high)]/10 text-[var(--status-red-text)]"
        />
      </div>

      <BucketCard
        title="5. Capabilities Not Currently Supported"
        subtitle="Backend capability registry statuses (never marked validated unless proven)"
        items={evidence.unsupported}
        icon={<XCircle className="h-4 w-4 text-[var(--text-secondary)]" />}
        toneClass="border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--text-secondary)]"
      />

      {/* Expandable Technical Details */}
      <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <button
          type="button"
          onClick={() => setTechExpanded((v) => !v)}
          className="flex w-full items-center justify-between px-4 py-3 text-left"
        >
          <div>
            <div className="font-display text-sm font-semibold text-[var(--text-primary)]">
              Technical Model, Calibration, CRS & Gate Details
            </div>
            <div className="text-xs text-[var(--text-secondary)]">
              Architecture, checkpoint SHA-256, evaluation metrics, isotonic calibration, G1/G2 records, and Stage 03E–06F capability matrix
            </div>
          </div>
          {techExpanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>

        {techExpanded && (
          <div className="space-y-4 border-t border-[var(--border-subtle)] p-4">
            <EvidenceDashboardPanel
              analysis={analysis}
              dataset={dataset}
              modelDetail={modelDetail}
              modelsList={modelsList}
              boulders={boulders}
              evidenceSummary={evidenceSummary}
              theme={theme}
            />

            {evidence.unknownReasons.length > 0 && (
              <PanelCard>
                <SectionHeader
                  title="Unknown-Reason Distribution Breakdown"
                  subtitle="Exact per-cell epistemic limitation counts"
                  action={<ShieldAlert className="h-4 w-4 text-[var(--status-amber-text)]" />}
                />
                <div className="divide-y divide-[var(--border-subtle)]/50 p-3 text-xs">
                  {evidence.unknownReasons.map((u) => (
                    <div key={u.code} className="flex flex-wrap items-center justify-between gap-2 py-2">
                      <div>
                        <span className="font-mono-tech font-semibold text-[var(--text-primary)]">{u.code}</span>
                        <div className="text-[11px] text-[var(--text-secondary)]">{u.meaning}</div>
                      </div>
                      <span className="font-mono-tech text-[11px] text-[var(--text-primary)]">
                        {u.count.toLocaleString()} cells
                      </span>
                    </div>
                  ))}
                </div>
              </PanelCard>
            )}

            <AdvancedCapabilitiesCard
              analysisId={analysisId}
              capabilitiesData={capabilitiesData}
              heightCheckResult={heightCheckResult}
              isCheckingHeight={isCheckingHeight}
              heightError={heightError}
              onCheckHeightClearance={onCheckHeightClearance}
              missionReport={missionReport}
              isFetchingReport={isFetchingReport}
              onFetchMissionReport={onFetchMissionReport}
              comparisonResult={comparisonResult}
              simulationResult={simulationResult}
            />
          </div>
        )}
      </div>
    </div>
  );
}
