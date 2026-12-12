"use client";

import React, { useMemo } from "react";
import { Cpu, Database, FlaskConical, ShieldAlert, Sparkles } from "lucide-react";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ProvenanceAndEvidenceCard } from "@/components/scientific/ProvenanceAndEvidenceCard";
import { AvailabilityBadge, MetricRow, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import { formatNullableNumber, shortHash } from "@/lib/utilities/format";
import type {
  AnalysisDetailResponse,
  DatasetMetadataResponse,
  EvidenceDashboardResponse,
  ModelDetailResponse,
  ModelSummaryResponse,
  SpatialBoulderFeature,
} from "@/types/lunaris";

export function EvidenceDashboardPanel({
  analysis,
  dataset,
  modelDetail,
  modelsList,
  boulders,
  evidenceSummary,
  theme,
}: {
  analysis?: AnalysisDetailResponse;
  dataset?: DatasetMetadataResponse;
  modelDetail?: ModelDetailResponse;
  modelsList: ModelSummaryResponse[];
  boulders: SpatialBoulderFeature[];
  evidenceSummary?: EvidenceDashboardResponse;
  theme: "dark" | "light";
}) {
  const srcEv = (evidenceSummary?.source_evidence ?? {}) as Record<string, unknown>;
  const aiEv = (evidenceSummary?.ai_evidence ?? {}) as Record<string, unknown>;
  const physEv = (evidenceSummary?.physical_evidence ?? {}) as Record<string, unknown>;
  const hazEv = (evidenceSummary?.hazard_evidence ?? {}) as Record<string, unknown>;
  const advEv = (evidenceSummary?.advanced_scientific_evidence ?? {}) as Record<string, unknown>;
  const misEv = (evidenceSummary?.mission_evidence ?? {}) as Record<string, unknown>;

  // Observed physical size-frequency bins directly from backend candidate catalogue (never extrapolated!)
  const sfdBins = useMemo(() => {
    const counts = { sub3: 0, b3_5: 0, b5_10: 0, gt10: 0 };
    for (const f of boulders) {
      const d = f.properties.equivalent_diameter_m ?? f.properties.feret_max_m;
      if (d === null || d === undefined) continue;
      if (d < 3.0) counts.sub3 += 1;
      else if (d <= 5.0) counts.b3_5 += 1;
      else if (d <= 10.0) counts.b5_10 += 1;
      else counts.gt10 += 1;
    }
    return [
      { band: "<3m", count: counts.sub3, color: "#6c757d" },
      { band: "3–5m", count: counts.b3_5, color: "#42d9f5" },
      { band: "5–10m", count: counts.b5_10, color: "#e9c46a" },
      { band: ">10m", count: counts.gt10, color: "#d62828" },
    ];
  }, [boulders]);

  const tickColor = theme === "light" ? "#334155" : "#93a4b8";
  const tooltipStyle =
    theme === "light"
      ? { backgroundColor: "#ffffff", borderColor: "#cbd5e1", color: "#0f172a", fontSize: 11 }
      : { backgroundColor: "#101620", borderColor: "#263344", color: "#edf2f7", fontSize: 11 };

  const unknownCounts = (hazEv.unknown_reason_counts ?? {}) as Record<string, number>;
  const valMetrics = (modelDetail?.validation_metrics ?? {}) as Record<string, unknown>;

  return (
    <div className="flex flex-col gap-3">
      {/* Domain 1 & 3: Observed Physical Distribution & Photometry Honesty */}
      <PanelCard>
        <SectionHeader
          title="Observed Size-Frequency Distribution"
          subtitle="Descriptive histogram of mapped candidates (unvalidated population fit)"
        />
        <div className="space-y-2.5 p-3 text-xs">
          <div className="h-32 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sfdBins} margin={{ top: 4, right: 8, left: -12, bottom: 0 }}>
                <XAxis dataKey="band" tick={{ fill: tickColor, fontSize: 10 }} />
                <YAxis tick={{ fill: tickColor, fontSize: 10 }} allowDecimals={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="count" radius={[3, 3, 0, 0]} isAnimationActive={false}>
                  {sfdBins.map((b) => (
                    <Cell key={b.band} fill={b.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <MetricRow
            label="Unioned Rock Area"
            value={formatNullableNumber(physEv.unioned_occupied_rock_area_m2 as number | null | undefined, 2, "m^2")}
          />
          <MetricRow
            label="Summed Polygon Area"
            value={formatNullableNumber(physEv.mapped_polygon_area_sum_m2 as number | null | undefined, 2, "m^2")}
          />
          <MetricRow
            label="Solar Photometry Status"
            value={String(advEv.photometry_status ?? "SOLAR_GEOMETRY_UNAVAILABLE")}
          />
          <MetricRow
            label="Valid Conditional Heights"
            value={`${String(advEv.valid_conditional_height_count ?? 0)} / ${boulders.length} boulders`}
          />
          <MetricRow
            label="Population Extrapolation"
            value={String(advEv.population_validation_status ?? "DESCRIPTIVE_ONLY")}
          />
          <MetricRow label="Combined Safety / Accuracy %" value="null (Never Fabricated)" muted />
        </div>
      </PanelCard>

      {/* Domain 2: Model Evidence & Registry */}
      <PanelCard>
        <SectionHeader
          title="Model Evidence & Registry"
          subtitle="Working fallback detector vs pending GPU validation runs"
          action={<Cpu className="h-4 w-4 text-[var(--accent-primary)]" />}
        />
        <div className="space-y-2 p-3 text-xs">
          {modelsList.map((m) => (
            <div
              key={m.model_id}
              className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2 text-[11px]"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono-tech font-semibold text-[var(--text-primary)]">{m.model_id}</span>
                <AvailabilityBadge
                  status={
                    m.scientifically_optimized
                      ? "AVAILABLE"
                      : m.checkpoint_available
                        ? "AVAILABLE_WITH_LIMITATIONS"
                        : "MISSING_REQUIRED_DATA"
                  }
                />
              </div>
              <div className="mt-1 flex flex-wrap items-center justify-between gap-2 font-mono-tech text-[10px] text-[var(--text-secondary)]">
                <span>Arch: {m.architecture}</span>
                <span>G1: {m.g1_status}</span>
                <span>SHA: {shortHash(m.checkpoint_sha256, 10)}</span>
              </div>
            </div>
          ))}

          {modelDetail && (
            <div className="rounded border border-[var(--border-subtle)]/70 p-2 text-[11px]">
              <div className="mb-1 flex items-center gap-1.5 font-semibold">
                <FlaskConical className="h-3.5 w-3.5 text-[var(--accent-secondary)]" />
                <span>Active Model Validation Notes</span>
              </div>
              <MetricRow label="Active Checkpoint" value={`${modelDetail.model_id} (${shortHash(modelDetail.checkpoint_sha256, 10)})`} />
              <MetricRow label="Evaluation Protocol" value={modelDetail.validation_methodology || "Stage 02B frozen val split"} />
              <MetricRow
                label="Native GSD & Provenance"
                value={
                  dataset?.gsd_m_per_px
                    ? `${dataset.gsd_m_per_px} m/px (${dataset.coordinate_system_mode})`
                    : String(srcEv.crs_id ?? "IAU_2015:30100")
                }
              />
              <MetricRow
                label="Independent Eval Status"
                value="NOT_BLIND (54-img test used once; 25 eval conflicts open)"
              />
              <MetricRow
                label="Calibration Status"
                value={
                  modelDetail.calibration_available_profiles.length > 0
                    ? `${modelDetail.calibration_available_profiles.join(", ")} (Isotonic OOF)`
                    : String(aiEv.calibration_status ?? "INSUFFICIENT_EVIDENCE")
                }
              />
              <MetricRow
                label="Detectability Floor"
                value={aiEv.detectability_supported ? "Supported" : "Limited (>= 5 px provisional; 1-3 px empty)"}
              />
              {typeof (valMetrics.box_mAP50 ?? valMetrics.box_map50) === "number" && (
                <MetricRow
                  label="Val Box P / R / mAP50"
                  value={`${typeof valMetrics.val_box_precision === "number" ? valMetrics.val_box_precision.toFixed(3) : "-"} / ${typeof valMetrics.val_box_recall === "number" ? valMetrics.val_box_recall.toFixed(3) : "-"} / ${Number(valMetrics.box_mAP50 ?? valMetrics.box_map50).toFixed(4)}`}
                />
              )}
              {typeof (valMetrics.mask_mAP50 ?? valMetrics.mask_map50) === "number" && (
                <MetricRow
                  label="Val Raster Mask mAP50 (ratio=4)"
                  value={Number(valMetrics.mask_mAP50 ?? valMetrics.mask_map50).toFixed(4)}
                />
              )}
              {typeof ((valMetrics.vector_benchmark_by_method as Record<string, Record<string, unknown>> | undefined)?.adaptive_multiscale?.mask_ap50_vector) === "number" && (
                <MetricRow
                  label="Vector Mask AP50 (Quick / Prec.)"
                  value={`${Number((valMetrics.vector_benchmark_by_method as Record<string, Record<string, unknown>>)?.standard_yolo?.mask_ap50_vector ?? 0).toFixed(4)} / ${Number((valMetrics.vector_benchmark_by_method as Record<string, Record<string, unknown>>).adaptive_multiscale.mask_ap50_vector).toFixed(4)}`}
                />
              )}
              {typeof ((valMetrics.vector_benchmark_by_method as Record<string, Record<string, unknown>> | undefined)?.adaptive_multiscale?.mask_ece_isotonic) === "number" && (
                <MetricRow
                  label="Mask ECE (Raw -> Isotonic, Prec.)"
                  value={`${Number((valMetrics.vector_benchmark_by_method as Record<string, Record<string, unknown>>).adaptive_multiscale.mask_ece_raw ?? 0).toFixed(4)} -> ${Number((valMetrics.vector_benchmark_by_method as Record<string, Record<string, unknown>>).adaptive_multiscale.mask_ece_isotonic).toFixed(4)}`}
                />
              )}
              {modelDetail.limitations && modelDetail.limitations.length > 0 && (
                <div className="mt-1.5 space-y-0.5 border-t border-[var(--border-subtle)]/40 pt-1 text-[10px] text-[var(--text-secondary)]">
                  {modelDetail.limitations.slice(0, 3).map((lim, idx) => (
                    <div key={idx}>• {lim}</div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </PanelCard>

      {/* Domain 4 & 6: Uncertainty & Unknown Semantics */}
      <PanelCard>
        <SectionHeader
          title="Uncertainty & Source Registry"
          subtitle="Observation gaps vs independent evidence availability"
          action={<Database className="h-4 w-4 text-[var(--accent-secondary)]" />}
        />
        <div className="space-y-1.5 p-3 text-xs">
          <MetricRow label="Imagery Source" value={String(srcEv.imagery_source ?? dataset?.dataset_id ?? "apollo17")} />
          <MetricRow label="CRS Definition" value={String(srcEv.crs_id ?? dataset?.crs_id ?? "IAU_2015:30100")} />
          <MetricRow
            label="Observed Surface"
            value={formatNullableNumber(srcEv.observed_area_m2 as number | null | undefined, 1, "m^2")}
          />
          <MetricRow
            label="Mission Compatibility"
            value={String(misEv.overall_compatibility_status ?? "PENDING")}
          />
          {Object.keys(unknownCounts).length > 0 && (
            <div className="mt-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2 text-[10px]">
              <div className="mb-1 flex items-center gap-1 font-semibold text-[var(--text-primary)]">
                <Sparkles className="h-3 w-3 text-[var(--accent-primary)]" />
                <span>UNKNOWN Reason Code Distribution</span>
              </div>
              {Object.entries(unknownCounts).map(([code, cnt]) => (
                <div key={code} className="flex justify-between font-mono-tech text-[var(--text-secondary)]">
                  <span>{code}</span>
                  <span>{cnt}</span>
                </div>
              ))}
            </div>
          )}
          <div className="mt-2 flex items-start gap-1.5 rounded border border-[#e9c46a]/45 bg-[#e9c46a]/10 p-2 text-[10px] text-[var(--status-amber-text)]">
            <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>
              {evidenceSummary?.scientific_disclaimer ??
                "UNKNOWN indicates missing coverage, dark proxy shadows, or unsupported resolution—never safe terrain."}
            </span>
          </div>
        </div>
      </PanelCard>

      {/* Capabilities & Analysis Header */}
      <ProvenanceAndEvidenceCard
        analysis={analysis}
        dataset={dataset}
        model={modelDetail}
        boulderCount={boulders.length}
        evidenceSummary={evidenceSummary}
      />
    </div>
  );
}
