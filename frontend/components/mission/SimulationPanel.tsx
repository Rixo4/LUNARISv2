"use client";

import React, { useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Crosshair,
  Loader2,
  Play,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AvailabilityBadge, Button, ErrorBanner, MetricRow, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type {
  BuiltinMissionProfile,
  CandidateSimulationRecord,
  SimulationRunRequestPayload,
  TouchdownSimulationResult,
} from "@/types/lunaris";

export interface SimulationPanelProps {
  analysisId: string | null;
  profiles: BuiltinMissionProfile[];
  selectedLanderProfileId: string;
  onSelectLanderProfileId: (id: string) => void;
  landingScreeningMode: "strict_scientific" | "exploratory_mapped_only";
  onSetLandingScreeningMode: (m: "strict_scientific" | "exploratory_mapped_only") => void;
  simulationResult: TouchdownSimulationResult | null;
  selectedCandidateId: string | null;
  onSelectCandidateId: (id: string | null) => void;
  selectedSampleIndex: number | null;
  onSelectSampleIndex: (idx: number | null) => void;
  isSubmitting: boolean;
  error: string | null | undefined;
  onRunSimulation: (payload: SimulationRunRequestPayload) => void;
  onSwitchTo2D: () => void;
  theme: "dark" | "light";
}

export function SimulationPanel({
  analysisId,
  profiles,
  selectedLanderProfileId,
  onSelectLanderProfileId,
  landingScreeningMode,
  onSetLandingScreeningMode,
  simulationResult,
  selectedCandidateId,
  onSelectCandidateId,
  selectedSampleIndex,
  onSelectSampleIndex,
  isSubmitting,
  error,
  onRunSimulation,
  onSwitchTo2D,
  theme,
}: SimulationPanelProps) {
  const landerProfiles = useMemo(
    () => profiles.filter((p) => p.mission_kind === "lander"),
    [profiles]
  );

  const [sigmaX, setSigmaX] = useState(2.0);
  const [sigmaY, setSigmaY] = useState(2.0);
  const [rhoXy, setRhoXy] = useState(0.0);
  const [orientSigma, setOrientSigma] = useState(0.0);
  const [samplingMethod, setSamplingMethod] = useState<"monte_carlo" | "sobol">("monte_carlo");
  const [stageMode, setStageMode] = useState<"two_stage" | "screening" | "finalist">("two_stage");
  const [seed, setSeed] = useState(42);
  const [includeSensitivity, setIncludeSensitivity] = useState(true);
  const [screeningN, setScreeningN] = useState(1000);
  const [finalistN, setFinalistN] = useState(10000);

  const handleMethodChange = (m: "monte_carlo" | "sobol") => {
    setSamplingMethod(m);
    if (m === "sobol") {
      setScreeningN(1024);
      setFinalistN(8192);
    } else {
      setScreeningN(1000);
      setFinalistN(10000);
    }
  };

  const candPool: CandidateSimulationRecord[] = useMemo(() => {
    if (!simulationResult) return [];
    return simulationResult.candidates.length > 0
      ? simulationResult.candidates
      : simulationResult.exploratory_candidates;
  }, [simulationResult]);

  const activeCand = useMemo(
    () => candPool.find((c) => c.candidate_id === selectedCandidateId) ?? candPool[0] ?? null,
    [candPool, selectedCandidateId]
  );

  const selectedSample = useMemo(
    () =>
      activeCand?.rendered_samples.find((s) => s.sample_index === selectedSampleIndex) ?? null,
    [activeCand, selectedSampleIndex]
  );

  const handleRun = () => {
    if (!analysisId) return;
    onSwitchTo2D();
    const safeScrN =
      samplingMethod === "sobol"
        ? Math.pow(2, Math.max(4, Math.min(13, Math.round(Math.log2(Math.max(16, screeningN))))))
        : screeningN;
    const safeFinN =
      samplingMethod === "sobol"
        ? Math.pow(2, Math.max(4, Math.min(13, Math.round(Math.log2(Math.max(16, finalistN))))))
        : finalistN;

    onRunSimulation({
      profile_id: selectedLanderProfileId,
      distribution: {
        distribution_id: `assumed_${samplingMethod}_sx${sigmaX}_sy${sigmaY}_s${seed}`,
        mean_x_m: 0.0,
        mean_y_m: 0.0,
        sigma_x_m: sigmaX,
        sigma_y_m: sigmaY,
        rho_xy: rhoXy,
        orientation_sigma_deg: orientSigma,
        nominal_orientation_deg: 0.0,
        seed,
        sampling_method: samplingMethod,
        sample_count: safeScrN,
        sobol_scramble_replicates: 4,
      },
      stage_mode: stageMode,
      screening_mode: landingScreeningMode,
      screening_sample_count: safeScrN,
      finalist_sample_count: safeFinN,
      search_settings: {
        position_step_m: 4.0,
        orientation_step_deg: 30.0,
        top_k: 5,
        min_separation_m: 6.0,
        max_exact_checks: 800,
      },
      include_sensitivity: includeSensitivity,
    });
  };

  return (
    <div className="flex flex-col gap-3">
      {/* Configuration Header */}
      <PanelCard>
        <SectionHeader
          title="Touchdown Exposure Distribution (Assumed)"
          subtitle="Seeded Monte Carlo & Sobol QMC — evaluates mapped & unknown conditional exposure ONLY"
          action={<Activity className="h-4 w-4 text-[var(--accent-primary)]" />}
        />
        <div className="space-y-2.5 p-3 text-xs">
          <div className="rounded border border-[#e9c46a]/40 bg-[#e9c46a]/10 p-2 text-[10px] text-[var(--status-amber-text)]">
            <AlertTriangle className="mr-1 inline h-3 w-3" />
            Assumed scenario dispersion ONLY (not NASA vehicle error specs). Neither-event complement is NOT mission survival probability.
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] text-[var(--text-secondary)]">Spacecraft Profile</label>
              <select
                aria-label="Simulation Spacecraft Profile"
                value={selectedLanderProfileId}
                onChange={(e) => onSelectLanderProfileId(e.target.value)}
                className="mt-0.5 w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 text-[11px]"
              >
                {landerProfiles.map((p) => (
                  <option key={p.profile_id} value={p.profile_id}>
                    {p.display_name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[10px] text-[var(--text-secondary)]">Scientific Gate Mode</label>
              <select
                aria-label="Simulation Gate Mode"
                value={landingScreeningMode}
                onChange={(e) =>
                  onSetLandingScreeningMode(
                    e.target.value as "strict_scientific" | "exploratory_mapped_only"
                  )
                }
                className="mt-0.5 w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 text-[11px]"
              >
                <option value="strict_scientific">Strict Scientific (Abstain on G1/G2)</option>
                <option value="exploratory_mapped_only">Exploratory Mapped-Only</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-4 gap-1.5 font-mono-tech text-[10px]">
            <label className="space-y-0.5">
              <span className="text-[var(--text-secondary)]">sigma_x (m)</span>
              <input
                type="number"
                step={0.25}
                min={0}
                max={20}
                value={sigmaX}
                onChange={(e) => setSigmaX(Math.max(0, Number(e.target.value) || 0))}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-1"
              />
            </label>
            <label className="space-y-0.5">
              <span className="text-[var(--text-secondary)]">sigma_y (m)</span>
              <input
                type="number"
                step={0.25}
                min={0}
                max={20}
                value={sigmaY}
                onChange={(e) => setSigmaY(Math.max(0, Number(e.target.value) || 0))}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-1"
              />
            </label>
            <label className="space-y-0.5">
              <span className="text-[var(--text-secondary)]">rho_xy</span>
              <input
                type="number"
                step={0.1}
                min={-0.95}
                max={0.95}
                value={rhoXy}
                onChange={(e) => setRhoXy(Math.max(-0.95, Math.min(0.95, Number(e.target.value) || 0)))}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-1"
              />
            </label>
            <label className="space-y-0.5">
              <span className="text-[var(--text-secondary)]">yaw_sig (°)</span>
              <input
                type="number"
                step={1}
                min={0}
                max={90}
                value={orientSigma}
                onChange={(e) => setOrientSigma(Math.max(0, Number(e.target.value) || 0))}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-1"
              />
            </label>
          </div>

          <div className="grid grid-cols-3 gap-1.5 font-mono-tech text-[10px]">
            <label className="space-y-0.5">
              <span className="text-[var(--text-secondary)]">Sampler</span>
              <select
                aria-label="Touchdown Sampling Method"
                value={samplingMethod}
                onChange={(e) => handleMethodChange(e.target.value as "monte_carlo" | "sobol")}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-1.5 py-1 text-[10px]"
              >
                <option value="monte_carlo">Monte Carlo (IID)</option>
                <option value="sobol">Sobol QMC (2^m)</option>
              </select>
            </label>
            <label className="space-y-0.5">
              <span className="text-[var(--text-secondary)]">Stage Mode</span>
              <select
                aria-label="Simulation Stage Mode"
                value={stageMode}
                onChange={(e) => setStageMode(e.target.value as "two_stage" | "screening" | "finalist")}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-1.5 py-1 text-[10px]"
              >
                <option value="two_stage">Two-Stage (Scr → Fin)</option>
                <option value="screening">Screening Only</option>
                <option value="finalist">Finalist Only</option>
              </select>
            </label>
            <label className="space-y-0.5">
              <span className="text-[var(--text-secondary)]">Seed</span>
              <input
                type="number"
                step={1}
                min={0}
                value={seed}
                onChange={(e) => setSeed(Math.max(0, Math.round(Number(e.target.value) || 0)))}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-1"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-1.5 font-mono-tech text-[10px]">
            <label className="space-y-0.5">
              <span className="text-[var(--text-secondary)]">Screening N</span>
              <input
                type="number"
                step={samplingMethod === "sobol" ? 128 : 250}
                min={64}
                max={10000}
                value={screeningN}
                onChange={(e) => setScreeningN(Math.max(64, Number(e.target.value) || 1000))}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-1"
              />
            </label>
            <label className="space-y-0.5">
              <span className="text-[var(--text-secondary)]">Finalist N</span>
              <input
                type="number"
                step={samplingMethod === "sobol" ? 1024 : 1000}
                min={64}
                max={20000}
                value={finalistN}
                onChange={(e) => setFinalistN(Math.max(64, Number(e.target.value) || 10000))}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-1"
              />
            </label>
          </div>

          <label className="flex items-center gap-1.5 text-[11px] text-[var(--text-secondary)]">
            <input
              type="checkbox"
              checked={includeSensitivity}
              onChange={(e) => setIncludeSensitivity(e.target.checked)}
              className="accent-[var(--accent-primary)]"
            />
            Compute 6-scenario sensitivity sweep (reusing standard normal draws)
          </label>

          <Button
            size="sm"
            variant="primary"
            className="w-full"
            disabled={!analysisId || isSubmitting}
            onClick={handleRun}
          >
            {isSubmitting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            Run Conditional Touchdown Simulation
          </Button>
          {error && <ErrorBanner title="Simulation Submission Failed" detail={error} />}
        </div>
      </PanelCard>

      {/* Simulation Outcome & Candidate Selector */}
      {simulationResult && (
        <PanelCard>
          <SectionHeader
            title="Exposure Intelligence & Ranking"
            subtitle={`${simulationResult.distribution.sampling_method.toUpperCase()} • ${simulationResult.runtime_ms.toFixed(0)} ms • ${simulationResult.cache_hit ? "Cached" : "Fresh"}`}
            action={
                <AvailabilityBadge
                  status={
                    simulationResult.outcome_status === "SUPPORTED"
                      ? "AVAILABLE"
                      : simulationResult.outcome_status === "LIMITED_SCREENING_ONLY"
                      ? "AVAILABLE_WITH_LIMITATIONS"
                      : "UNAVAILABLE"
                  }
                />
            }
          />
          <div className="space-y-2.5 p-3 text-xs">
            {simulationResult.stale && (
              <div className="rounded border border-[#E9C46A]/60 bg-[#E9C46A]/15 p-2 text-[10px] text-[#E9C46A]">
                <AlertTriangle className="mr-1 inline h-3 w-3" />
                <strong>STALE RESULT ({simulationResult.revision_id}):</strong> Underlying review revision or hazard thresholds changed. Re-run simulation above to update recommendations.
              </div>
            )}
            {candPool.length === 0 ? (
              <div className="rounded border border-[#e76f51]/40 bg-[#e76f51]/10 p-2 text-[11px] text-[#FF9F89]">
                <ShieldAlert className="mr-1 inline h-3.5 w-3.5" />
                <strong>Strict Scientific Abstention ({simulationResult.outcome_status}):</strong>{" "}
                {simulationResult.gate_assessment.blocking_reasons[0] ?? "Zero eligible candidates."}
              </div>
            ) : (
              <>
                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[10px] text-[var(--text-secondary)]">
                    <span>Ranked Alternatives (Lexicographic: P(H∪U) → P(H) → Clear)</span>
                    <span>{candPool.length} sites</span>
                  </div>
                  {candPool.map((c) => {
                    const isSel = activeCand?.candidate_id === c.candidate_id;
                    return (
                      <button
                        key={c.candidate_id}
                        type="button"
                        onClick={() => {
                          onSelectCandidateId(c.candidate_id);
                          onSelectSampleIndex(null);
                        }}
                        className={`flex w-full items-center justify-between rounded border px-2 py-1.5 text-left text-[11px] transition-colors ${
                          isSel
                            ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/12"
                            : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] hover:border-[var(--accent-primary)]/50"
                        }`}
                      >
                        <div>
                          <div className="flex items-center gap-1 font-medium text-[var(--text-primary)]">
                            <span>#{c.risk_rank}</span>
                            <span className="font-mono-tech text-[10px]">{c.candidate_id.slice(0, 22)}</span>
                            {c.pareto_optimal && (
                              <span className="rounded bg-[var(--accent-secondary)]/20 px-1 py-0.5 text-[9px] text-[var(--accent-secondary)]">
                                <Sparkles className="mr-0.5 inline h-2.5 w-2.5" />
                                Pareto
                              </span>
                            )}
                          </div>
                          <div className="font-mono-tech text-[10px] text-[var(--text-secondary)]">
                            Clr med {c.exposure.clearance_quantiles.median_m.toFixed(1)}m · θ={c.theta_deg.toFixed(0)}°
                          </div>
                        </div>
                        <div className="text-right font-mono-tech text-[10px]">
                          <div className="text-[#42D9F5]">P(H∪U) {(c.exposure.p_h_or_u * 100).toFixed(2)}%</div>
                          <div className="text-[var(--text-secondary)]">
                            H {(c.exposure.p_h * 100).toFixed(1)}% · U {(c.exposure.p_u * 100).toFixed(1)}%
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>

                {activeCand && (
                  <>
                    {/* Conditional Exposure Metrics & Uncertainty Intervals */}
                    <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2 space-y-1">
                      <div className="flex items-center justify-between text-[10px] text-[var(--text-secondary)]">
                        <span>Full Simulated N={activeCand.full_sample_count.toLocaleString()}</span>
                        <span>Rendered Subset={activeCand.rendered_sample_count}</span>
                      </div>
                      <MetricRow
                        label="P(H) Mapped Obstacle Event"
                        value={`${(activeCand.exposure.p_h * 100).toFixed(2)}% (${activeCand.exposure.h_count}/${activeCand.exposure.sample_count})`}
                      />
                      <MetricRow
                        label="P(U) Unknown / Outside AOI"
                        value={`${(activeCand.exposure.p_u * 100).toFixed(2)}% (${activeCand.exposure.u_count}/${activeCand.exposure.sample_count})`}
                      />
                      <MetricRow
                        label="P(H ∩ U) Joint Overlap"
                        value={`${(activeCand.exposure.p_h_and_u * 100).toFixed(2)}% (${activeCand.exposure.h_and_u_count})`}
                      />
                      <MetricRow
                        label="P(H ∪ U) Combined Exposure"
                        value={`${(activeCand.exposure.p_h_or_u * 100).toFixed(2)}% (${activeCand.exposure.h_or_u_count})`}
                      />
                      <MetricRow
                        label="Neither Mapped Event Observed"
                        value={`${(activeCand.exposure.complement_neither_fraction * 100).toFixed(2)}% (${activeCand.exposure.neither_count})`}
                      />

                      {activeCand.exposure.intervals_applicable && activeCand.exposure.intervals?.p_h_or_u ? (
                        <div className="mt-1 rounded border border-[#42D9F5]/25 bg-[#42D9F5]/8 p-1.5 text-[10px] font-mono-tech">
                          95% Wilson CI [P(H∪U)]:{" "}
                          <span className="text-[var(--accent-primary)]">
                            [{(activeCand.exposure.intervals.p_h_or_u.lower * 100).toFixed(2)}%,{" "}
                            {(activeCand.exposure.intervals.p_h_or_u.upper * 100).toFixed(2)}%]
                          </span>
                          <div className="text-[9px] text-[var(--text-secondary)]">
                            Quantifies IID sampling variance ONLY (zero H events still yields nonzero upper bound).
                          </div>
                        </div>
                      ) : activeCand.exposure.sobol_variability?.p_h_or_u ? (
                        <div className="mt-1 rounded border border-[#9275FF]/30 bg-[#9275FF]/10 p-1.5 text-[10px] font-mono-tech">
                          Sobol Scramble Variability ({activeCand.exposure.sobol_variability.p_h_or_u.replicate_count} reps): std ={" "}
                          {(activeCand.exposure.sobol_variability.p_h_or_u.std_dev * 100).toFixed(3)}%
                          <div className="text-[9px] text-[var(--text-secondary)]">
                            IID Wilson intervals omitted for quasi-Monte Carlo Sobol points.
                          </div>
                        </div>
                      ) : null}

                      <div className="pt-1 border-t border-[var(--border-subtle)] text-[10px] font-mono-tech grid grid-cols-3 gap-1">
                        <div>Min: {activeCand.exposure.clearance_quantiles.min_m.toFixed(2)}m</div>
                        <div>P05: {activeCand.exposure.clearance_quantiles.p05_m.toFixed(2)}m</div>
                        <div>Med: {activeCand.exposure.clearance_quantiles.median_m.toFixed(2)}m</div>
                      </div>
                    </div>

                    {/* Convergence Trace Recharts Plot */}
                    {activeCand.convergence_trace.length > 1 && (
                      <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2">
                        <div className="mb-1 flex items-center justify-between text-[10px] text-[var(--text-secondary)]">
                          <span>
                            <BarChart3 className="mr-1 inline h-3 w-3 text-[var(--accent-primary)]" />
                            Empirical Convergence (P(H∪U) %)
                          </span>
                        </div>
                        <div className="h-28 w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart
                              data={activeCand.convergence_trace.map((pt) => ({
                                n: Number(pt.sample_count),
                                pct: Number((Number(pt.p_h_or_u ?? 0) * 100).toFixed(2)),
                              }))}
                            >
                              <CartesianGrid strokeDasharray="3 3" stroke={theme === "dark" ? "#1e293b" : "#cbd5e1"} />
                              <XAxis dataKey="n" tick={{ fontSize: 9 }} />
                              <YAxis tick={{ fontSize: 9 }} width={30} />
                              <Tooltip />
                              <Area type="monotone" dataKey="pct" stroke="#42D9F5" fill="#42D9F5" fillOpacity={0.2} />
                            </AreaChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    )}

                    {/* Touchdown Realization Inspector */}
                    <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2">
                      <div className="mb-1 flex items-center justify-between text-[10px] text-[var(--text-secondary)]">
                        <span>
                          <Crosshair className="mr-1 inline h-3 w-3 text-[#42D9F5]" />
                          Simulated Touchdowns (Click to inspect pose on 2D map)
                        </span>
                        <span className="font-mono-tech">H● U◆ BOTH■ OK○</span>
                      </div>
                      <div className="max-h-28 space-y-1 overflow-y-auto pr-1">
                        {activeCand.rendered_samples.slice(0, 40).map((s) => {
                          const isPick = selectedSampleIndex === s.sample_index;
                          return (
                            <button
                              key={s.sample_index}
                              type="button"
                              onClick={() => onSelectSampleIndex(isPick ? null : s.sample_index)}
                              className={`flex w-full items-center justify-between rounded border px-1.5 py-0.5 text-[10px] font-mono-tech ${
                                isPick
                                  ? "border-[#42D9F5] bg-[#42D9F5]/15"
                                  : "border-[var(--border-subtle)] hover:bg-[var(--bg-elevated)]"
                              }`}
                            >
                              <span>
                                #{s.sample_index} ({s.dx_m >= 0 ? "+" : ""}{s.dx_m.toFixed(1)}, {s.dy_m >= 0 ? "+" : ""}{s.dy_m.toFixed(1)})
                              </span>
                              <span
                                className={
                                  s.event_category === "H_ONLY" || s.event_category === "BOTH"
                                    ? "text-[#FF8A8A]"
                                    : s.event_category === "U_ONLY"
                                    ? "text-[#E9C46A]"
                                    : "text-[#5AD4C4]"
                                }
                              >
                                {s.event_category} · {s.nominal_clearance_m.toFixed(1)}m
                              </span>
                            </button>
                          );
                        })}
                      </div>
                      {selectedSample && (
                        <div className="mt-1.5 rounded border border-[#42D9F5]/40 bg-[#42D9F5]/10 p-1.5 text-[10px] font-mono-tech">
                          <CheckCircle2 className="mr-1 inline h-3 w-3 text-[#42D9F5]" />
                          Touchdown #{selectedSample.sample_index}: ({selectedSample.x_m.toFixed(1)}m, {selectedSample.y_m.toFixed(1)}m, {selectedSample.theta_deg.toFixed(1)}°)
                          {" • "}Flags: {selectedSample.cause_flags.length > 0 ? selectedSample.cause_flags.join(", ") : "NONE"}
                        </div>
                      )}
                    </div>
                  </>
                )}

                {/* Sensitivity Table */}
                {simulationResult.sensitivity_runs.length > 0 && (
                  <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2">
                    <div className="mb-1 text-[10px] font-semibold text-[var(--text-secondary)]">
                      Conditional Parameter Sensitivity (Shared Normal Draws)
                    </div>
                    <div className="space-y-1 text-[10px] font-mono-tech">
                      {simulationResult.sensitivity_runs.map((sr, idx) => (
                        <div key={String(sr.variation_id ?? idx)} className="flex justify-between border-b border-[var(--border-subtle)]/50 pb-0.5">
                          <span className="truncate pr-2">{String(sr.label)}</span>
                          <span className="shrink-0 text-[#42D9F5]">
                            {(Number(sr.p_h_or_u ?? 0) * 100).toFixed(2)}%
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </PanelCard>
      )}
    </div>
  );
}
