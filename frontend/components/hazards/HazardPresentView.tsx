"use client";

import React from "react";
import { FileText, ShieldAlert, X } from "lucide-react";
import { EpistemicPill } from "@/components/hazards/EpistemicPill";
import Regional2DCanvas from "@/components/viewer/Regional2DCanvas";
import { Button, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type { HazardIntelligenceSynthesis } from "@/lib/hazards/hazardIntelligenceModel";
import type { SpatialBoulderFeature, VisualizationLayerDescriptor } from "@/types/lunaris";

export function HazardPresentView({
  analysisId,
  revisionId,
  hazardVersion,
  synthesis,
  layers,
  boulders,
  layerOpacities,
  onOpenReport,
  onExitPresent,
}: {
  analysisId: string | null;
  revisionId: string;
  hazardVersion: number;
  synthesis: HazardIntelligenceSynthesis;
  layers: VisualizationLayerDescriptor[];
  boulders: SpatialBoulderFeature[];
  layerOpacities: Record<string, number>;
  onOpenReport: () => void;
  onExitPresent: () => void;
}) {
  const { overview, stats, scenarios, implications } = synthesis;

  return (
    <div className="space-y-4">
      {/* Clean Briefing Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[var(--border-strong)] bg-[var(--bg-surface)] px-4 py-3">
        <div className="space-y-0.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-display text-sm font-semibold text-[var(--text-primary)]">
              Hazard Intelligence Briefing — {synthesis.datasetName}
            </span>
            <EpistemicPill status={synthesis.epistemicStatus} />
          </div>
          <div className="font-mono-tech text-[11px] text-[var(--text-secondary)]">
            Analysis {analysisId ?? "—"} · Revision {revisionId} · Hazard h{hazardVersion} · G1{" "}
            {stats.g1Passed ? "PASSED" : "NOT_PASSED"} · Flight Certified: false
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button size="xs" variant="secondary" onClick={onOpenReport}>
            <FileText className="h-3.5 w-3.5" />
            Open Full 11-Section Report
          </Button>
          <Button size="xs" variant="ghost" onClick={onExitPresent}>
            <X className="h-3.5 w-3.5" />
            Exit Present
          </Button>
        </div>
      </div>

      {/* Main Presentation Split: Left Map + Right Narrative Findings */}
      <div className="grid gap-4 lg:grid-cols-12">
        <PanelCard className="overflow-hidden lg:col-span-7">
          <SectionHeader
            title="Classified Surface & Mapped Obstacles"
            subtitle="Read-only presentation map view"
            action={
              <div className="font-mono-tech flex items-center gap-2.5 text-[10px]">
                <span className="text-[var(--hazard-low)]">● Low ({stats.lowPct.toFixed(1)}%)</span>
                <span className="text-[var(--hazard-caution)]">▲ Caution ({stats.cautionPct.toFixed(1)}%)</span>
                <span className="text-[var(--hazard-high)]">◆ High ({stats.highPct.toFixed(1)}%)</span>
                <span className="text-[var(--text-secondary)]">? Unknown ({stats.unknownPct.toFixed(1)}%)</span>
              </div>
            }
          />
          <div className="relative h-[460px] w-full bg-[#05070b] lg:h-[560px]">
            <Regional2DCanvas
              analysisId={analysisId}
              layers={layers}
              enabledLayers={{
                orthomosaic: true,
                hazard_classification: true,
              }}
              layerOpacities={{ ...layerOpacities, hazard_classification: 0.6 }}
              boulders={boulders}
              selectedBoulderId={null}
              hoveredBoulderId={null}
              showPolygons
              showCentroids={false}
              activeInspectLayerId="hazard_classification"
              cameraCommand={null}
              onSelectBoulder={() => {}}
              onSelectCell={() => {}}
            />
          </div>
        </PanelCard>

        <div className="space-y-4 lg:col-span-5">
          <PanelCard>
            <SectionHeader title="Executive Summary" />
            <div className="space-y-2 p-3.5 text-xs leading-relaxed text-[var(--text-primary)]">
              <p>{overview.examinedSummary}</p>
              <p className="text-[var(--text-secondary)]">{overview.detectedHazardsSummary}</p>
              <div className="flex items-start gap-1.5 rounded-[4px] border border-[var(--hazard-caution)]/45 bg-[var(--hazard-caution)]/10 p-2 text-[11px] text-[var(--status-amber-text)]">
                <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{overview.limitationsMeaning}</span>
              </div>
            </div>
          </PanelCard>

          <PanelCard>
            <SectionHeader title={`Key Scenarios (${scenarios.length})`} />
            <div className="space-y-2 p-3 text-xs">
              {scenarios.slice(0, 4).map((scn) => (
                <div key={scn.id} className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[var(--text-primary)]">{scn.title}</span>
                    <EpistemicPill status={scn.epistemicStatus} compact />
                  </div>
                  <p className="mt-1 text-[11px] text-[var(--text-secondary)]">{scn.finding}</p>
                </div>
              ))}
            </div>
          </PanelCard>

          <PanelCard>
            <SectionHeader title="Mission Implications" />
            <ul className="space-y-2 p-3.5 text-xs text-[var(--text-secondary)]">
              {implications.map((imp) => (
                <li key={imp.id} className="leading-snug">
                  <strong className="text-[var(--text-primary)]">• {imp.title}:</strong> {imp.implication}
                </li>
              ))}
            </ul>
          </PanelCard>
        </div>
      </div>
    </div>
  );
}
