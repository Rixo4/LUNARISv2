"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  CopyPlus,
  GitCompare,
  Layers,
  Loader2,
  Play,
  ShieldAlert,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AvailabilityBadge, Button, ErrorBanner, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type {
  BuiltinMissionProfile,
  MissionComparisonRequestPayload,
  MissionComparisonResult,
  MissionScenarioCreatePayload,
  MissionScenarioRecord,
} from "@/types/lunaris";

export interface MissionComparePanelProps {
  analysisId: string | null;
  profiles: BuiltinMissionProfile[];
  selectedLanderProfileId: string;
  scenarios: MissionScenarioRecord[];
  comparisonResult: MissionComparisonResult | null;
  isCreatingScenario: boolean;
  isSubmittingComparison: boolean;
  error: string | null | undefined;
  onCreateScenario: (payload: MissionScenarioCreatePayload) => void;
  onDuplicateScenario?: (scenarioId: string, label: string) => void;
  onRunComparison: (payload: MissionComparisonRequestPayload) => void;
  theme: "dark" | "light";
}

export function MissionComparePanel({
  analysisId,
  profiles,
  selectedLanderProfileId,
  scenarios,
  comparisonResult,
  isCreatingScenario,
  isSubmittingComparison,
  error,
  onCreateScenario,
  onDuplicateScenario,
  onRunComparison,
  theme,
}: MissionComparePanelProps) {
  const landerProfiles = useMemo(
    () => profiles.filter((p) => p.mission_kind === "lander"),
    [profiles]
  );

  const [compareKind, setCompareKind] = useState<"paired_baselines" | "multi_scenario">("paired_baselines");
  const [scenarioLabel, setScenarioLabel] = useState("Custom Scenario Snapshot");
  const [scenarioProfileId, setScenarioProfileId] = useState(selectedLanderProfileId || "standard_lander_4m");
  const [scenarioSigma, setScenarioSigma] = useState(2.0);
  const [sampleCount, setSampleCount] = useState(500);
  const [selectedScenarioIds, setSelectedScenarioIds] = useState<string[]>([]);

  const toggleScenarioId = (sid: string) => {
    setSelectedScenarioIds((prev) =>
      prev.includes(sid) ? prev.filter((x) => x !== sid) : [...prev, sid]
    );
  };

  const handleSaveScenario = () => {
    if (!analysisId) return;
    onCreateScenario({
      label: scenarioLabel.trim() || `${scenarioProfileId} (sigma=${scenarioSigma}m)`,
      profile_id: scenarioProfileId,
      distribution: {
        distribution_id: `scen_${scenarioProfileId}_s${scenarioSigma}`,
        sigma_x_m: scenarioSigma,
        sigma_y_m: scenarioSigma,
        sample_count: sampleCount,
        seed: 42,
      },
      search_settings: {
        position_step_m: 4.0,
        orientation_step_deg: 30.0,
        max_exact_checks: 600,
      },
      screening_mode: "exploratory_mapped_only",
      stage_mode: "screening",
      parent_scenario_id: scenarios[0]?.scenario_id ?? null,
    });
  };

  const handleRunComparison = () => {
    if (!analysisId) return;
    if (compareKind === "paired_baselines") {
      onRunComparison({
        comparison_kind: "paired_baselines",
        profile_id: scenarioProfileId,
        distribution: {
          distribution_id: `cmp_${scenarioProfileId}_s${scenarioSigma}`,
          sigma_x_m: scenarioSigma,
          sigma_y_m: scenarioSigma,
          sample_count: sampleCount,
          seed: 42,
        },
        search_settings: {
          position_step_m: 4.0,
          orientation_step_deg: 30.0,
          max_exact_checks: 600,
        },
        sample_count: sampleCount,
        sampling_method: "monte_carlo",
        seed: 42,
      });
    } else {
      const ids =
        selectedScenarioIds.length >= 2
          ? selectedScenarioIds
          : scenarios.slice(0, 2).map((s) => s.scenario_id);
      onRunComparison({
        comparison_kind: "multi_scenario",
        scenario_ids: ids,
        sample_count: sampleCount,
        sampling_method: "monte_carlo",
        seed: 42,
      });
    }
  };

  const chartData = useMemo(() => {
    if (!comparisonResult) return [];
    if (comparisonResult.comparison_kind === "paired_baselines" && comparisonResult.baseline_outcomes) {
      return comparisonResult.baseline_outcomes.map((o) => ({
        name: o.method_id === "fixed_threshold" ? "Fixed" : o.method_id === "centre_point" ? "Centre" : "LUNARIS",
        pH: o.p_h !== null ? Number((o.p_h * 100).toFixed(2)) : 0,
        pU: o.p_u !== null ? Number((o.p_u * 100).toFixed(2)) : 0,
        pHU: o.p_h_or_u !== null ? Number((o.p_h_or_u * 100).toFixed(2)) : 0,
        abstained: o.abstained,
      }));
    }
    if (comparisonResult.scenario_entries) {
      return comparisonResult.scenario_entries.map((s) => ({
        name: String(s.label ?? s.scenario_id).slice(0, 14),
        pH: s.p_h != null ? Number((Number(s.p_h) * 100).toFixed(2)) : 0,
        pU: s.p_u != null ? Number((Number(s.p_u) * 100).toFixed(2)) : 0,
        pHU: s.p_h_or_u != null ? Number((Number(s.p_h_or_u) * 100).toFixed(2)) : 0,
        abstained: Boolean(s.abstained),
      }));
    }
    return [];
  }, [comparisonResult]);

  return (
    <div className="flex flex-col gap-3">
      {/* Mode & Scenario Builder */}
      <PanelCard>
        <SectionHeader
          title="LUNARIS COMPARE (Paired Benchmarks & Scenarios)"
          subtitle="Shared offsets across methods & scenarios — AI inference never re-executed"
          action={<GitCompare className="h-4 w-4 text-[var(--accent-secondary)]" />}
        />
        <div className="space-y-2.5 p-3 text-xs">
          <div className="grid grid-cols-2 gap-1.5">
            <Button
              size="xs"
              variant={compareKind === "paired_baselines" ? "primary" : "secondary"}
              onClick={() => setCompareKind("paired_baselines")}
            >
              Paired Baselines (A / B / LUNARIS)
            </Button>
            <Button
              size="xs"
              variant={compareKind === "multi_scenario" ? "primary" : "secondary"}
              onClick={() => setCompareKind("multi_scenario")}
            >
              Multi-Scenario ({scenarios.length})
            </Button>
          </div>

          <div className="grid grid-cols-3 gap-1.5 text-[10px]">
            <div>
              <label className="text-[var(--text-secondary)]">Spacecraft</label>
              <select
                aria-label="Compare Spacecraft Profile"
                value={scenarioProfileId}
                onChange={(e) => setScenarioProfileId(e.target.value)}
                className="mt-0.5 w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-1.5 py-1 text-[10px]"
              >
                {landerProfiles.map((p) => (
                  <option key={p.profile_id} value={p.profile_id}>
                    {p.display_name}
                  </option>
                ))}
              </select>
            </div>
            <label className="space-y-0.5 font-mono-tech">
              <span className="text-[var(--text-secondary)]">Sigma XY (m)</span>
              <input
                type="number"
                step={0.5}
                min={0}
                max={20}
                value={scenarioSigma}
                onChange={(e) => setScenarioSigma(Math.max(0, Number(e.target.value) || 0))}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-1"
              />
            </label>
            <label className="space-y-0.5 font-mono-tech">
              <span className="text-[var(--text-secondary)]">Paired N</span>
              <input
                type="number"
                step={250}
                min={100}
                max={10000}
                value={sampleCount}
                onChange={(e) => setSampleCount(Math.max(100, Number(e.target.value) || 500))}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-1"
              />
            </label>
          </div>

          {compareKind === "multi_scenario" && (
            <div className="space-y-1.5 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2">
              <div className="flex gap-1">
                <input
                  type="text"
                  aria-label="Scenario Snapshot Label"
                  value={scenarioLabel}
                  onChange={(e) => setScenarioLabel(e.target.value)}
                  className="min-w-0 flex-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 text-[11px]"
                  placeholder="Scenario label (e.g. Heavy 8m sigma=4m)"
                />
                <Button
                  size="xs"
                  variant="secondary"
                  disabled={!analysisId || isCreatingScenario}
                  onClick={handleSaveScenario}
                >
                  {isCreatingScenario ? <Loader2 className="h-3 w-3 animate-spin" /> : <CopyPlus className="h-3 w-3" />}
                  Save Scenario
                </Button>
              </div>
              <div className="max-h-24 space-y-1 overflow-y-auto text-[10px]">
                {scenarios.length === 0 ? (
                  <div className="text-[var(--text-secondary)]">
                    Save &gt;= 2 immutable scenario snapshots above to run multi-scenario paired comparisons.
                  </div>
                ) : (
                  scenarios.map((sc) => {
                    const checked = selectedScenarioIds.includes(sc.scenario_id);
                    return (
                      <label
                        key={sc.scenario_id}
                        className="flex cursor-pointer items-center justify-between rounded border border-[var(--border-subtle)] px-1.5 py-1"
                      >
                        <span className="flex items-center gap-1.5">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleScenarioId(sc.scenario_id)}
                            className="accent-[var(--accent-primary)]"
                          />
                          <span>{sc.label}</span>
                        </span>
                        <span className="flex items-center gap-1.5 font-mono-tech text-[9px] text-[var(--text-secondary)]">
                          <span>
                            {String(sc.profile.profile_id ?? "")} · σ={String(sc.distribution.sigma_x_m ?? "")}m
                          </span>
                          {onDuplicateScenario && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.preventDefault();
                                onDuplicateScenario(sc.scenario_id, `${sc.label} (Clone)`);
                              }}
                              className="rounded border border-[var(--border-subtle)] px-1 py-0.5 text-[9px] text-[var(--accent-primary)] hover:bg-[var(--bg-elevated)]"
                            >
                              Clone
                            </button>
                          )}
                        </span>
                      </label>
                    );
                  })
                )}
              </div>
            </div>
          )}

          <Button
            size="sm"
            variant="primary"
            className="w-full"
            disabled={
              !analysisId ||
              isSubmittingComparison ||
              (compareKind === "multi_scenario" && scenarios.length < 2)
            }
            onClick={handleRunComparison}
          >
            {isSubmittingComparison ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {compareKind === "paired_baselines" ? "Run Paired Baseline Audit" : "Run Multi-Scenario Comparison"}
          </Button>
          {error && <ErrorBanner title="Comparison Failed" detail={error} />}
        </div>
      </PanelCard>

      {/* Comparison Results & Paired Statistics */}
      {comparisonResult && (
        <PanelCard>
          <SectionHeader
            title={
              comparisonResult.comparison_kind === "paired_baselines"
                ? "Paired Baseline Comparison Results"
                : "Multi-Scenario Comparison Results"
            }
            subtitle={`${comparisonResult.runtime_ms.toFixed(0)} ms • AI inference skipped`}
            action={
                <AvailabilityBadge
                  status={
                    comparisonResult.evidence_compatible === false
                      ? "UNAVAILABLE"
                      : "AVAILABLE_WITH_LIMITATIONS"
                  }
                />
            }
          />
          <div className="space-y-2.5 p-3 text-xs">
            {comparisonResult.stale && (
              <div className="rounded border border-[#E9C46A]/60 bg-[#E9C46A]/15 p-2 text-[10px] text-[#E9C46A]">
                <AlertTriangle className="mr-1 inline h-3 w-3" />
                <strong>STALE COMPARISON ({comparisonResult.revision_id}):</strong> Underlying analysis revision or hazard version changed since this comparison ran.
              </div>
            )}
            {comparisonResult.evidence_compatible === false && comparisonResult.compatibility_warnings && (
              <div className="rounded border border-[#e76f51]/50 bg-[#e76f51]/15 p-2 text-[10px] text-[#FF9F89]">
                <AlertTriangle className="mr-1 inline h-3 w-3" />
                {comparisonResult.compatibility_warnings.join(" ")}
              </div>
            )}

            {chartData.length > 0 && (
              <div className="h-36 w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke={theme === "dark" ? "#1e293b" : "#cbd5e1"} />
                    <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 9 }} width={30} unit="%" />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: "9px" }} />
                    <Bar dataKey="pH" name="P(H)%" fill="#E76F51" />
                    <Bar dataKey="pU" name="P(U)%" fill="#E9C46A" />
                    <Bar dataKey="pHU" name="P(H∪U)%" fill="#42D9F5" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}

            {comparisonResult.baseline_outcomes &&
              comparisonResult.baseline_outcomes.map((o) => (
                <div
                  key={o.method_id}
                  className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2 text-[10px]"
                >
                  <div className="flex items-center justify-between font-medium">
                    <span>{o.method_label}</span>
                    {o.abstained ? (
                      <span className="rounded bg-[#e76f51]/20 px-1.5 py-0.5 text-[#FF9F89]">ABSTAINED</span>
                    ) : (
                      <span className="font-mono-tech text-[#42D9F5]">
                        P(H∪U) {((o.p_h_or_u ?? 0) * 100).toFixed(2)}%
                      </span>
                    )}
                  </div>
                  <div className="mt-1 grid grid-cols-3 gap-1 font-mono-tech text-[var(--text-secondary)]">
                    <div>Examined: {o.positions_examined} pos</div>
                    <div>Retained: {(o.nominal_retained_fraction * 100).toFixed(1)}%</div>
                    <div className={o.false_acceptance_against_mapped > 0 ? "text-[#FF8A8A]" : "text-[#5AD4C4]"}>
                      False Acc: {o.false_acceptance_against_mapped}
                    </div>
                  </div>
                  {o.abstained && o.abstention_reason && (
                    <div className="mt-1 text-[#FF9F89]">
                      <ShieldAlert className="mr-1 inline h-3 w-3" />
                      {o.abstention_reason} (Exposure unavailable — never scored as 0%)
                    </div>
                  )}
                </div>
              ))}

            {comparisonResult.scenario_entries &&
              comparisonResult.scenario_entries.map((se, i) => (
                <div
                  key={String(se.scenario_id ?? i)}
                  className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2 text-[10px]"
                >
                  <div className="flex items-center justify-between font-medium">
                    <span>
                      <Layers className="mr-1 inline h-3 w-3 text-[var(--accent-primary)]" />
                      {String(se.label)}
                    </span>
                    <span className="font-mono-tech text-[#42D9F5]">
                      {se.p_h_or_u != null ? `P(H∪U) ${(Number(se.p_h_or_u) * 100).toFixed(2)}%` : "ABSTAINED"}
                    </span>
                  </div>
                  <div className="mt-0.5 font-mono-tech text-[var(--text-secondary)]">
                    Body {String(se.body_width_m)}×{String(se.body_length_m)}m · σ={String(se.sigma_x_m)}m · Candidates:{" "}
                    {String(se.retained_candidates_count)} · Clr {se.nominal_clearance_m != null ? `${Number(se.nominal_clearance_m).toFixed(1)}m` : "n/a"}
                  </div>
                </div>
              ))}

            {comparisonResult.paired_differences.length > 0 && (
              <div className="rounded border border-[#42D9F5]/25 bg-[#42D9F5]/8 p-2 text-[10px] font-mono-tech">
                <div className="font-semibold text-[var(--text-primary)]">Paired Difference Summary (Shared Realizations)</div>
                {comparisonResult.paired_differences.map((pd, i) => (
                  <div key={i} className="mt-1">
                    <span>
                      {String(pd.method_a)} − {String(pd.method_b)}:{" "}
                    </span>
                    {pd.comparable ? (
                      <span className="text-[#42D9F5]">
                        ΔP(H∪U) = {(Number(pd.delta_p_h_or_u ?? 0) * 100).toFixed(2)} percentage pts
                      </span>
                    ) : (
                      <span className="text-[#FF9F89]">Not comparable ({String(pd.reason)})</span>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </PanelCard>
      )}
    </div>
  );
}
